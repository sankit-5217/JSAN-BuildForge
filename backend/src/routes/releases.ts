import { Router, Response, Request } from 'express';
import { z } from 'zod';
import { prisma } from '../lib/prisma';
import { asyncHandler, createError } from '../lib/errors';
import { authorizeProject } from '../middleware/auth';

const router = Router();

const createReleaseSchema = z.object({
  projectId: z.string().cuid(),
  version: z.string().min(1).max(50),
  title: z.string().max(200).optional(),
  changelog: z.string().optional(),
  artifactIds: z.array(z.string().cuid()).optional(),
  status: z.enum(['DRAFT', 'PUBLISHED', 'ARCHIVED']).default('DRAFT'),
  createdById: z.string().cuid(),
});

const updateReleaseSchema = z.object({
  version: z.string().min(1).max(50).optional(),
  title: z.string().max(200).optional(),
  changelog: z.string().optional(),
  artifactIds: z.array(z.string().cuid()).optional(),
  status: z.enum(['DRAFT', 'PUBLISHED', 'ARCHIVED']).optional(),
});

// GET /api/releases - List releases with filters
router.get('/', asyncHandler(async (req, res: Response) => {
  const { projectId, status, limit = '50', offset = '0' } = req.query;

  const where: any = {};
  if (projectId) where.projectId = projectId as string;
  if (status) where.status = status as string;

  const [releases, total] = await Promise.all([
    prisma.release.findMany({
      where,
      include: {
        project: { select: { id: true, name: true, slug: true } },
        createdBy: { select: { id: true, name: true, email: true } },
        artifacts: {
          include: {
            artifact: {
              include: {
                build: { select: { id: true, number: true } },
                uploadedBy: { select: { id: true, name: true, email: true } },
              },
            },
          },
        },
      },
      orderBy: { createdAt: 'desc' },
      take: parseInt(limit as string, 10),
      skip: parseInt(offset as string, 10),
    }),
    prisma.release.count({ where }),
  ]);

  // Serialize BigInt fileSize in artifacts
  const serializedReleases = releases.map(r => ({
    ...r,
    artifacts: r.artifacts.map(ra => ({
      ...ra,
      artifact: {
        ...ra.artifact,
        fileSize: Number(ra.artifact.fileSize),
      },
    })),
  }));

  res.json({ releases: serializedReleases, total, limit: parseInt(limit as string, 10), offset: parseInt(offset as string, 10) });
}));

// GET /api/releases/:id - Get release details
router.get('/:id', asyncHandler(async (req, res: Response) => {
  const { id } = req.params;

  const release = await prisma.release.findUnique({
    where: { id },
    include: {
      project: { select: { id: true, name: true, slug: true } },
      createdBy: { select: { id: true, name: true, email: true } },
      artifacts: {
        include: {
          artifact: {
            include: {
              build: { select: { id: true, number: true, status: true } },
              uploadedBy: { select: { id: true, name: true, email: true } },
            },
          },
        },
      },
    },
  });

  if (!release) throw createError('Release not found', 404);

  // Serialize BigInt fileSize in artifacts
  const serializedRelease = {
    ...release,
    artifacts: release.artifacts.map(ra => ({
      ...ra,
      artifact: {
        ...ra.artifact,
        fileSize: Number(ra.artifact.fileSize),
      },
    })),
  };

  res.json(serializedRelease);
}));

// POST /api/releases - Create new release (requires DEVELOPER+)
router.post('/', asyncHandler(authorizeProject(['OWNER', 'ADMIN', 'DEVELOPER'])), asyncHandler(async (req: Request, res: Response) => {
  const data = createReleaseSchema.parse(req.body);

  // Verify project exists
  const project = await prisma.project.findUnique({ where: { id: data.projectId } });
  if (!project) throw createError('Project not found', 404);

  // Verify artifacts exist and belong to project
  if (data.artifactIds && data.artifactIds.length > 0) {
    const artifacts = await prisma.artifact.findMany({
      where: { id: { in: data.artifactIds } },
    });
    if (artifacts.length !== data.artifactIds.length) {
      throw createError('One or more artifacts not found', 404);
    }
    const invalidArtifacts = artifacts.filter(a => a.projectId !== data.projectId);
    if (invalidArtifacts.length > 0) {
      throw createError('One or more artifacts do not belong to the project', 400);
    }
  }

  const release = await prisma.release.create({
    data: {
      projectId: data.projectId,
      version: data.version,
      title: data.title,
      changelog: data.changelog,
      status: data.status,
      createdById: data.createdById,
      publishedAt: data.status === 'PUBLISHED' ? new Date() : null,
      artifacts: data.artifactIds ? {
        create: data.artifactIds.map(artifactId => ({ artifactId })),
      } : undefined,
    },
    include: {
      project: { select: { id: true, name: true, slug: true } },
      createdBy: { select: { id: true, name: true, email: true } },
      artifacts: {
        include: {
          artifact: {
            include: {
              build: { select: { id: true, number: true } },
              uploadedBy: { select: { id: true, name: true, email: true } },
            },
          },
        },
      },
    },
  });

  // Serialize BigInt fileSize
  const serializedRelease = {
    ...release,
    artifacts: release.artifacts.map(ra => ({
      ...ra,
      artifact: {
        ...ra.artifact,
        fileSize: Number(ra.artifact.fileSize),
      },
    })),
  };

  res.status(201).json(serializedRelease);
}));

// PUT /api/releases/:id - Update release (requires DEVELOPER+)
router.put('/:id', asyncHandler(authorizeProject(['OWNER', 'ADMIN', 'DEVELOPER'])), asyncHandler(async (req: Request, res: Response) => {
  const { id } = req.params;
  const data = updateReleaseSchema.parse(req.body);

  const existingRelease = await prisma.release.findUnique({ where: { id } });
  if (!existingRelease) throw createError('Release not found', 404);

  // If artifactIds provided, verify they exist and belong to project
  if (data.artifactIds) {
    const artifacts = await prisma.artifact.findMany({
      where: { id: { in: data.artifactIds } },
    });
    if (artifacts.length !== data.artifactIds.length) {
      throw createError('One or more artifacts not found', 404);
    }
    const invalidArtifacts = artifacts.filter(a => a.projectId !== existingRelease.projectId);
    if (invalidArtifacts.length > 0) {
      throw createError('One or more artifacts do not belong to the project', 400);
    }
  }

  const release = await prisma.release.update({
    where: { id },
    data: {
      version: data.version,
      title: data.title,
      changelog: data.changelog,
      status: data.status,
      publishedAt: data.status === 'PUBLISHED' && existingRelease.status !== 'PUBLISHED' ? new Date() : existingRelease.publishedAt,
      artifacts: data.artifactIds ? {
        deleteMany: {},
        create: data.artifactIds.map(artifactId => ({ artifactId })),
      } : undefined,
    },
    include: {
      project: { select: { id: true, name: true, slug: true } },
      createdBy: { select: { id: true, name: true, email: true } },
      artifacts: {
        include: {
          artifact: {
            include: {
              build: { select: { id: true, number: true } },
              uploadedBy: { select: { id: true, name: true, email: true } },
            },
          },
        },
      },
    },
  });

  // Serialize BigInt fileSize
  const serializedRelease = {
    ...release,
    artifacts: release.artifacts.map(ra => ({
      ...ra,
      artifact: {
        ...ra.artifact,
        fileSize: Number(ra.artifact.fileSize),
      },
    })),
  };

  res.json(serializedRelease);
}));

// POST /api/releases/:id/publish - Publish release (requires DEVELOPER+)
router.post('/:id/publish', asyncHandler(authorizeProject(['OWNER', 'ADMIN', 'DEVELOPER'])), asyncHandler(async (req: Request, res: Response) => {
  const { id } = req.params;

  const release = await prisma.release.update({
    where: { id },
    data: {
      status: 'PUBLISHED',
      publishedAt: new Date(),
    },
    include: {
      project: { select: { id: true, name: true, slug: true } },
      createdBy: { select: { id: true, name: true, email: true } },
      artifacts: {
        include: {
          artifact: {
            include: {
              build: { select: { id: true, number: true } },
              uploadedBy: { select: { id: true, name: true, email: true } },
            },
          },
        },
      },
    },
  });

  // Serialize BigInt fileSize
  const serializedRelease = {
    ...release,
    artifacts: release.artifacts.map(ra => ({
      ...ra,
      artifact: {
        ...ra.artifact,
        fileSize: Number(ra.artifact.fileSize),
      },
    })),
  };

  res.json(serializedRelease);
}));

// POST /api/releases/:id/archive - Archive release (requires DEVELOPER+)
router.post('/:id/archive', asyncHandler(authorizeProject(['OWNER', 'ADMIN', 'DEVELOPER'])), asyncHandler(async (req: Request, res: Response) => {
  const { id } = req.params;

  const release = await prisma.release.update({
    where: { id },
    data: { status: 'ARCHIVED' },
    include: {
      project: { select: { id: true, name: true, slug: true } },
      createdBy: { select: { id: true, name: true, email: true } },
      artifacts: {
        include: {
          artifact: {
            include: {
              build: { select: { id: true, number: true } },
              uploadedBy: { select: { id: true, name: true, email: true } },
            },
          },
        },
      },
    },
  });

  // Serialize BigInt fileSize
  const serializedRelease = {
    ...release,
    artifacts: release.artifacts.map(ra => ({
      ...ra,
      artifact: {
        ...ra.artifact,
        fileSize: Number(ra.artifact.fileSize),
      },
    })),
  };

  res.json(serializedRelease);
}));

// DELETE /api/releases/:id - Delete release (requires DEVELOPER+)
router.delete('/:id', asyncHandler(authorizeProject(['OWNER', 'ADMIN', 'DEVELOPER'])), asyncHandler(async (req: Request, res: Response) => {
  const { id } = req.params;

  await prisma.release.delete({ where: { id } });
  res.status(204).send();
}));

export default router;