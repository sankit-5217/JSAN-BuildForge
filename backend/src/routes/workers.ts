import { Router, Response } from 'express';
import { z } from 'zod';
import { prisma } from '../lib/prisma';
import { asyncHandler, createError } from '../lib/errors';

const router = Router();

const createWorkerSchema = z.object({
  name: z.string().min(1).max(100),
  capabilities: z.array(z.string()).default([]),
  maxParallel: z.number().int().positive().default(1),
});

const updateWorkerSchema = createWorkerSchema.partial().extend({
  status: z.enum(['ONLINE', 'OFFLINE', 'BUSY', 'MAINTENANCE']).optional(),
  currentLoad: z.number().int().min(0).optional(),
});

// GET /api/workers - List all workers
router.get('/', asyncHandler(async (req, res: Response) => {
  const workers = await prisma.worker.findMany({
    include: {
      _count: { select: { builds: true } },
    },
    orderBy: { createdAt: 'desc' },
  });
  res.json(workers);
}));

// GET /api/workers/:id - Get worker details
router.get('/:id', asyncHandler(async (req, res: Response) => {
  const { id } = req.params;

  const worker = await prisma.worker.findUnique({
    where: { id },
    include: {
      builds: {
        take: 10,
        orderBy: { createdAt: 'desc' },
        include: { project: { select: { id: true, name: true, slug: true } } },
      },
    },
  });

  if (!worker) throw createError('Worker not found', 404);
  res.json(worker);
}));

// POST /api/workers - Register new worker
router.post('/', asyncHandler(async (req, res: Response) => {
  const data = createWorkerSchema.parse(req.body);

  const worker = await prisma.worker.create({ data });
  res.status(201).json(worker);
}));

// PATCH /api/workers/:id - Update worker (heartbeat, status, etc.)
router.patch('/:id', asyncHandler(async (req, res: Response) => {
  const { id } = req.params;
  const data = updateWorkerSchema.parse(req.body);

  const worker = await prisma.worker.update({
    where: { id },
    data: {
      ...data,
      lastSeen: new Date(),
    },
  });

  res.json(worker);
}));

// DELETE /api/workers/:id - Remove worker
router.delete('/:id', asyncHandler(async (req, res: Response) => {
  const { id } = req.params;

  await prisma.worker.delete({ where: { id } });
  res.status(204).send();
}));

// POST /api/workers/:id/heartbeat - Worker heartbeat
router.post('/:id/heartbeat', asyncHandler(async (req, res: Response) => {
  const { id } = req.params;
  const { status, currentLoad } = req.body;

  const worker = await prisma.worker.update({
    where: { id },
    data: {
      lastSeen: new Date(),
      ...(status && { status }),
      ...(currentLoad !== undefined && { currentLoad }),
    },
  });

  res.json(worker);
}));

export default router;