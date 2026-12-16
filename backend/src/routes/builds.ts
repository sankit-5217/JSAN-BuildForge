import { Router, Response, Request } from 'express';
import { z } from 'zod';
import { prisma } from '../lib/prisma';
import { asyncHandler, createError } from '../lib/errors';
import { authorizeProject } from '../middleware/auth';

const router = Router();

const createBuildSchema = z.object({
  projectId: z.string().cuid(),
  branch: z.string().default('main'),
  commitSha: z.string().min(7).max(40),
  commitMsg: z.string().optional(),
  trigger: z.enum(['MANUAL', 'PUSH', 'PR', 'SCHEDULED', 'API']).default('MANUAL'),
  triggeredById: z.string().cuid(),
});

// GET /api/builds - List builds with filters
router.get('/', asyncHandler(async (req, res: Response) => {
  const { projectId, status, limit = '50', offset = '0' } = req.query;

  const where: any = {};
  if (projectId) where.projectId = projectId as string;
  if (status) where.status = status as string;

  const [builds, total] = await Promise.all([
    prisma.build.findMany({
      where,
      include: {
        project: { select: { id: true, name: true, slug: true } },
        triggeredBy: { select: { id: true, name: true, email: true } },
        worker: { select: { id: true, name: true } },
        _count: { select: { artifacts: true } },
      },
      orderBy: { createdAt: 'desc' },
      take: parseInt(limit as string, 10),
      skip: parseInt(offset as string, 10),
    }),
    prisma.build.count({ where }),
  ]);

  res.json({ builds, total, limit: parseInt(limit as string, 10), offset: parseInt(offset as string, 10) });
}));

// GET /api/builds/:id - Get build details
router.get('/:id', asyncHandler(async (req, res: Response) => {
  const { id } = req.params;

  const build = await prisma.build.findUnique({
    where: { id },
    include: {
      project: { select: { id: true, name: true, slug: true } },
      triggeredBy: { select: { id: true, name: true, email: true, avatarUrl: true } },
      worker: { select: { id: true, name: true, status: true } },
      artifacts: true,
    },
  });

  if (!build) throw createError('Build not found', 404);
  res.json(build);
}));

// POST /api/builds - Create new build (requires DEVELOPER+)
router.post('/', asyncHandler(authorizeProject(['OWNER', 'ADMIN', 'DEVELOPER'])), asyncHandler(async (req: Request, res: Response) => {
  const data = createBuildSchema.parse(req.body);

  // Verify project exists
  const project = await prisma.project.findUnique({ where: { id: data.projectId } });
  if (!project) throw createError('Project not found', 404);

  // Get next build number for project
  const lastBuild = await prisma.build.findFirst({
    where: { projectId: data.projectId },
    orderBy: { number: 'desc' },
    select: { number: true },
  });

  const build = await prisma.build.create({
    data: {
      ...data,
      number: (lastBuild?.number ?? 0) + 1,
      status: 'PENDING',
    },
    include: {
      project: { select: { id: true, name: true, slug: true } },
      triggeredBy: { select: { id: true, name: true, email: true } },
    },
  });

  res.status(201).json(build);
}));

// PATCH /api/builds/:id - Update build (requires DEVELOPER+)
router.patch('/:id', asyncHandler(authorizeProject(['OWNER', 'ADMIN', 'DEVELOPER'])), asyncHandler(async (req: Request, res: Response) => {
  const { id } = req.params;
  const { status, logs, error, startedAt, finishedAt, duration, workerId, queuedAt } = req.body;

  const build = await prisma.build.update({
    where: { id },
    data: {
      ...(status && { status }),
      ...(logs && { logs }),
      ...(error && { error }),
      ...(startedAt && { startedAt: new Date(startedAt) }),
      ...(finishedAt && { finishedAt: new Date(finishedAt) }),
      ...(duration && { duration }),
      ...(workerId && { workerId }),
      ...(queuedAt && { queuedAt: new Date(queuedAt) }),
    },
    include: {
      project: { select: { id: true, name: true, slug: true } },
      triggeredBy: { select: { id: true, name: true, email: true } },
      worker: { select: { id: true, name: true } },
    },
  });

  res.json(build);
}));

// POST /api/builds/:id/cancel - Cancel a build (requires DEVELOPER+)
router.post('/:id/cancel', asyncHandler(authorizeProject(['OWNER', 'ADMIN', 'DEVELOPER'])), asyncHandler(async (req: Request, res: Response) => {
  const { id } = req.params;

  const build = await prisma.build.findUnique({ where: { id } });
  if (!build) throw createError('Build not found', 404);

  if (['SUCCESS', 'FAILED', 'CANCELLED'].includes(build.status)) {
    throw createError('Build already completed', 400);
  }

  const updated = await prisma.build.update({
    where: { id },
    data: { status: 'CANCELLED', finishedAt: new Date() },
  });

  res.json(updated);
}));

// GET /api/builds/:id/logs/stream - SSE endpoint for live logs
router.get('/:id/logs/stream', asyncHandler(async (req, res: Response) => {
  const { id } = req.params;

  const build = await prisma.build.findUnique({ where: { id } });
  if (!build) throw createError('Build not found', 404);

  // Set SSE headers
  res.setHeader('Content-Type', 'text/event-stream');
  res.setHeader('Cache-Control', 'no-cache');
  res.setHeader('Connection', 'keep-alive');
  res.setHeader('X-Accel-Buffering', 'no'); // Disable nginx buffering
  res.flushHeaders();

  // Send initial logs if any
  if (build.logs) {
    res.write(`data: ${JSON.stringify({ type: 'logs', content: build.logs })}\n\n`);
  }

  // Send current status
  res.write(`data: ${JSON.stringify({ type: 'status', status: build.status })}\n\n`);

  // Keep connection alive with heartbeat
  const heartbeat = setInterval(() => {
    res.write(`: heartbeat\n\n`);
  }, 15000);

  // Track connection for cleanup
  const clientId = `${id}-${Date.now()}`;

  // Poll for updates (in production, use Redis pub/sub or WebSocket)
  const pollInterval = setInterval(async () => {
    try {
      const currentBuild = await prisma.build.findUnique({
        where: { id },
        select: { logs: true, status: true, finishedAt: true, error: true },
      });

      if (!currentBuild) {
        res.write(`data: ${JSON.stringify({ type: 'error', message: 'Build not found' })}\n\n`);
        clearInterval(pollInterval);
        clearInterval(heartbeat);
        res.end();
        return;
      }

      // Send new logs if available
      if (currentBuild.logs && currentBuild.logs !== build.logs) {
        res.write(`data: ${JSON.stringify({ type: 'logs', content: currentBuild.logs })}\n\n`);
        // Note: In production, you'd want to send only new lines, not full logs
      }

      // Send status update if changed
      if (currentBuild.status !== build.status) {
        res.write(`data: ${JSON.stringify({ type: 'status', status: currentBuild.status })}\n\n`);
      }

      // If build finished, send final event and close
      if (['SUCCESS', 'FAILED', 'CANCELLED'].includes(currentBuild.status)) {
        res.write(`data: ${JSON.stringify({
          type: 'complete',
          status: currentBuild.status,
          error: currentBuild.error,
          finishedAt: currentBuild.finishedAt
        })}\n\n`);
        clearInterval(pollInterval);
        clearInterval(heartbeat);
        res.end();
      }
    } catch (err) {
      console.error('SSE poll error:', err);
    }
  }, 2000);

  // Cleanup on client disconnect
  req.on('close', () => {
    clearInterval(pollInterval);
    clearInterval(heartbeat);
  });
}));

// POST /api/builds/:id/progress - Worker reports build progress (logs, status)
const buildProgressSchema = z.object({
  status: z.enum(['QUEUED', 'RUNNING', 'SUCCESS', 'FAILED', 'CANCELLED']).optional(),
  logs: z.string().optional(),
  error: z.string().optional(),
  startedAt: z.string().datetime().optional(),
  finishedAt: z.string().datetime().optional(),
  duration: z.number().int().optional(),
  artifacts: z.array(z.object({
    name: z.string(),
    type: z.string(),
    filePath: z.string(),
    fileSize: z.number(),
    checksum: z.string(),
  })).optional(),
});

router.post('/:id/progress', asyncHandler(async (req, res: Response) => {
  const { id } = req.params;
  const data = buildProgressSchema.parse(req.body);

  const build = await prisma.build.findUnique({ where: { id } });
  if (!build) throw createError('Build not found', 404);

  // Verify the requesting worker matches the assigned worker
  // In production, this would use worker authentication
  if (build.workerId && req.body.workerId && build.workerId !== req.body.workerId) {
    throw createError('Build assigned to different worker', 403);
  }

  const updateData: any = {};
  if (data.status) updateData.status = data.status;
  if (data.logs !== undefined) updateData.logs = data.logs;
  if (data.error !== undefined) updateData.error = data.error;
  if (data.startedAt) updateData.startedAt = new Date(data.startedAt);
  if (data.finishedAt) updateData.finishedAt = new Date(data.finishedAt);
  if (data.duration !== undefined) updateData.duration = data.duration;

  const updatedBuild = await prisma.build.update({
    where: { id },
    data: updateData,
  });

  // If build completed, decrement worker load
  if (['SUCCESS', 'FAILED', 'CANCELLED'].includes(data.status || '')) {
    if (build.workerId) {
      await prisma.worker.update({
        where: { id: build.workerId },
        data: {
          currentLoad: { decrement: 1 },
          status: 'ONLINE',
        },
      });
    }
  }

  // If artifacts provided, create them
  if (data.artifacts && data.artifacts.length > 0) {
    for (const artifact of data.artifacts) {
      await prisma.artifact.create({
        data: {
          projectId: build.projectId,
          buildId: build.id,
          name: artifact.name,
          type: artifact.type as any,
          filePath: artifact.filePath,
          fileSize: artifact.fileSize,
          checksum: artifact.checksum,
          uploadedById: build.triggeredById,
        },
      });
    }
  }

  res.json(updatedBuild);
}));

export default router;