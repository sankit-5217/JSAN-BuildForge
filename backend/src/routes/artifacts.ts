import { Router, Response, Request } from 'express';
import multer from 'multer';
import { z } from 'zod';
import * as path from 'path';
import { prisma } from '../lib/prisma';
import { asyncHandler, createError } from '../lib/errors';
import { getStorageProvider, generateFilePath, calculateChecksum, verifySignedUrl } from '../services/storage';
import { authorizeProject } from '../middleware/auth';

const router = Router();

// Configure multer for memory storage (files up to 100MB)
const upload = multer({
  storage: multer.memoryStorage(),
  limits: { fileSize: 100 * 1024 * 1024 }, // 100MB
  fileFilter: (_req, file, cb) => {
    const allowedTypes = ['application/vnd.android.package-archive', 'application/zip', 'application/octet-stream', 'application/x-tar', 'application/gzip'];
    const allowedExts = ['.apk', '.aab', '.ipa', '.zip', '.tar.gz', '.tgz'];
    const ext = file.originalname.toLowerCase().slice(file.originalname.lastIndexOf('.'));
    if (allowedTypes.includes(file.mimetype) || allowedExts.includes(ext)) {
      cb(null, true);
    } else {
      cb(new Error('Invalid file type. Allowed: APK, AAB, IPA, ZIP, TAR.GZ'));
    }
  },
});

const createArtifactSchema = z.object({
  projectId: z.string().cuid(),
  buildId: z.string().cuid(),
  name: z.string().min(1).max(255),
  type: z.enum(['APK', 'AAB', 'IPA', 'ZIP', 'TAR_GZ', 'OTHER']),
  filePath: z.string().min(1),
  fileSize: z.number().int().positive(),
  checksum: z.string().length(64), // SHA256 hex
  uploadedById: z.string().cuid(),
});

// GET /api/artifacts - List artifacts with filters
router.get('/', asyncHandler(async (req, res: Response) => {
  const { projectId, buildId, type, limit = '50', offset = '0' } = req.query;

  const where: any = {};
  if (projectId) where.projectId = projectId as string;
  if (buildId) where.buildId = buildId as string;
  if (type) where.type = type as string;

  const [artifacts, total] = await Promise.all([
    prisma.artifact.findMany({
      where,
      include: {
        project: { select: { id: true, name: true, slug: true } },
        build: { select: { id: true, number: true, status: true } },
        uploadedBy: { select: { id: true, name: true, email: true } },
      },
      orderBy: { createdAt: 'desc' },
      take: parseInt(limit as string, 10),
      skip: parseInt(offset as string, 10),
    }),
    prisma.artifact.count({ where }),
  ]);

  // Convert BigInt to number for JSON serialization
  const serializedArtifacts = artifacts.map(a => ({
    ...a,
    fileSize: Number(a.fileSize),
  }));

  res.json({ artifacts: serializedArtifacts, total, limit: parseInt(limit as string, 10), offset: parseInt(offset as string, 10) });
}));

// GET /api/artifacts/:id - Get artifact details
router.get('/:id', asyncHandler(async (req, res: Response) => {
  const { id } = req.params;

  const artifact = await prisma.artifact.findUnique({
    where: { id },
    include: {
      project: { select: { id: true, name: true, slug: true } },
      build: { select: { id: true, number: true, status: true, projectId: true } },
      uploadedBy: { select: { id: true, name: true, email: true } },
    },
  });

  if (!artifact) throw createError('Artifact not found', 404);
  res.json({ ...artifact, fileSize: Number(artifact.fileSize) });
}));

// POST /api/artifacts/upload - Upload artifact file (requires DEVELOPER+)
router.post('/upload', asyncHandler(authorizeProject(['OWNER', 'ADMIN', 'DEVELOPER'])), upload.single('file'), asyncHandler(async (req: Request, res: Response) => {
  const { projectId, buildId, name, type, uploadedById } = req.body;
  const file = req.file;

  if (!file) throw createError('No file uploaded', 400);
  if (!projectId || !buildId || !name || !type || !uploadedById) {
    throw createError('Missing required fields: projectId, buildId, name, type, uploadedById', 400);
  }

  // Verify build exists and belongs to project
  const build = await prisma.build.findUnique({ where: { id: buildId } });
  if (!build) throw createError('Build not found', 404);
  if (build.projectId !== projectId) throw createError('Build does not belong to project', 400);

  // Generate storage path
  const filePath = generateFilePath(projectId, buildId, name);
  const checksum = calculateChecksum(file.buffer);
  const fileSize = BigInt(file.buffer.length);

  // Upload to storage
  const storage = getStorageProvider();
  await storage.upload(filePath, file.buffer, file.mimetype);

  // Create artifact record
  const artifact = await prisma.artifact.create({
    data: {
      projectId,
      buildId,
      name,
      type,
      filePath,
      fileSize,
      checksum,
      uploadedById,
    },
    include: {
      project: { select: { id: true, name: true, slug: true } },
      build: { select: { id: true, number: true } },
      uploadedBy: { select: { id: true, name: true, email: true } },
    },
  });

  res.status(201).json({ ...artifact, fileSize: Number(artifact.fileSize) });
}));

// POST /api/artifacts - Register artifact metadata (requires DEVELOPER+)
router.post('/', asyncHandler(authorizeProject(['OWNER', 'ADMIN', 'DEVELOPER'])), asyncHandler(async (req, res: Response) => {
  const data = createArtifactSchema.parse(req.body);

  // Verify build exists and belongs to project
  const build = await prisma.build.findUnique({ where: { id: data.buildId } });
  if (!build) throw createError('Build not found', 404);
  if (build.projectId !== data.projectId) throw createError('Build does not belong to project', 400);

  const artifact = await prisma.artifact.create({
    data,
    include: {
      project: { select: { id: true, name: true, slug: true } },
      build: { select: { id: true, number: true } },
      uploadedBy: { select: { id: true, name: true, email: true } },
    },
  });

  res.status(201).json({ ...artifact, fileSize: Number(artifact.fileSize) });
}));

// GET /api/artifacts/:id/download-url - Get signed download URL
router.get('/:id/download-url', asyncHandler(async (req, res: Response) => {
  const { id } = req.params;
  const { expiresIn = '3600' } = req.query; // Default 1 hour

  const artifact = await prisma.artifact.findUnique({ where: { id } });
  if (!artifact) throw createError('Artifact not found', 404);

  const storage = getStorageProvider();
  const signedUrl = await storage.getSignedUrl(artifact.filePath, parseInt(expiresIn as string, 10));

  res.json({ downloadUrl: signedUrl, expiresIn: parseInt(expiresIn as string, 10) });
}));

// GET /api/artifacts/download/:filePath - Download artifact via signed URL
router.get('/download/:filePath(*)', asyncHandler(async (req: Request, res: Response) => {
  const { filePath } = req.params;
  const { token, expires } = req.query;

  if (!token || !expires) {
    throw createError('Missing token or expiry', 400);
  }

  if (!verifySignedUrl(token as string, filePath)) {
    throw createError('Invalid or expired download link', 403);
  }

  const storage = getStorageProvider();
  const fileExists = await storage.fileExists(filePath);
  if (!fileExists) {
    throw createError('File not found in storage', 404);
  }

  const content = await storage.download(filePath);

  // Get artifact for proper filename
  const artifact = await prisma.artifact.findFirst({ where: { filePath } });
  const filename = artifact?.name || path.basename(filePath);

  res.setHeader('Content-Disposition', `attachment; filename="${filename}"`);
  res.setHeader('Content-Type', 'application/octet-stream');
  res.setHeader('Content-Length', content.length);
  res.send(content);
}));

// DELETE /api/artifacts/:id - Delete artifact record (not file)
router.delete('/:id', asyncHandler(async (req, res: Response) => {
  const { id } = req.params;

  await prisma.artifact.delete({ where: { id } });
  res.status(204).send();
}));

export default router;