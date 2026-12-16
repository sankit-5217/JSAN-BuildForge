import { Router, Response, Request } from 'express';
import { z } from 'zod';
import { prisma } from '../lib/prisma';
import { asyncHandler, createError } from '../lib/errors';
import { authorizeGlobal } from '../middleware/auth';

const router = Router();

// Validation schemas
const createProjectSchema = z.object({
  name: z.string().min(1).max(100),
  slug: z.string().min(1).max(50).regex(/^[a-z0-9-]+$/),
  description: z.string().max(500).optional(),
  repository: z.string().url().optional().or(z.literal('')),
  branch: z.string().max(100).default('main'),
});

const updateProjectSchema = createProjectSchema.partial();

// GET /api/projects - List all projects user has access to
router.get('/', asyncHandler(async (req: Request, res: Response) => {
  const userId = req.user!.id;

  const memberships = await prisma.projectMember.findMany({
    where: { userId, project: { isActive: true } },
    include: {
      project: {
        include: {
          _count: { select: { builds: true, members: true } },
        },
      },
    },
    orderBy: { project: { createdAt: 'desc' } },
  });

  const projects = memberships.map(m => m.project);
  res.json(projects);
}));

// GET /api/projects/:id - Get project by ID or slug
router.get('/:id', asyncHandler(async (req: Request, res: Response) => {
  const { id } = req.params;
  const userId = req.user!.id;

  const project = await prisma.project.findFirst({
    where: {
      OR: [{ id }, { slug: id }],
      isActive: true,
      members: { some: { userId } },
    },
    include: {
      members: { include: { user: { select: { id: true, name: true, email: true, avatarUrl: true } } } },
      _count: { select: { builds: true, artifacts: true } },
    },
  });

  if (!project) throw createError('Project not found', 404);
  res.json(project);
}));

// POST /api/projects - Create new project (ADMIN only)
router.post('/', asyncHandler(authorizeGlobal(['ADMIN'])), asyncHandler(async (req: Request, res: Response) => {
  const data = createProjectSchema.parse(req.body);
  const userId = req.user!.id;

  // Check slug uniqueness
  const existing = await prisma.project.findUnique({ where: { slug: data.slug } });
  if (existing) throw createError('Slug already exists', 409);

  const project = await prisma.project.create({
    data: {
      ...data,
      members: {
        create: {
          userId,
          role: 'OWNER',
        },
      },
    },
    include: {
      members: { include: { user: { select: { id: true, name: true, email: true, avatarUrl: true } } } },
    },
  });
  res.status(201).json(project);
}));

// PATCH /api/projects/:id - Update project (ADMIN only)
router.patch('/:id', asyncHandler(authorizeGlobal(['ADMIN'])), asyncHandler(async (req, res: Response) => {
  const { id } = req.params;
  const data = updateProjectSchema.parse(req.body);

  const project = await prisma.project.update({
    where: { id },
    data,
  });
  res.json(project);
}));

// DELETE /api/projects/:id - Soft delete project (ADMIN only)
router.delete('/:id', asyncHandler(authorizeGlobal(['ADMIN'])), asyncHandler(async (req, res: Response) => {
  const { id } = req.params;

  await prisma.project.update({
    where: { id },
    data: { isActive: false },
  });
  res.status(204).send();
}));

export default router;