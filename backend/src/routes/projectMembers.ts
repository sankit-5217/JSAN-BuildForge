import { Router, Response } from 'express';
import { z } from 'zod';
import { prisma } from '../lib/prisma';
import { asyncHandler, createError } from '../lib/errors';

const router = Router({ mergeParams: true });

const addMemberSchema = z.object({
  userId: z.string().cuid(),
  role: z.enum(['OWNER', 'ADMIN', 'DEVELOPER', 'VIEWER']).default('DEVELOPER'),
});

const updateMemberSchema = z.object({
  role: z.enum(['OWNER', 'ADMIN', 'DEVELOPER', 'VIEWER']),
});

// GET /api/projects/:projectId/members - List project members
router.get('/', asyncHandler(async (req, res: Response) => {
  const { projectId } = req.params;

  const members = await prisma.projectMember.findMany({
    where: { projectId },
    include: {
      user: {
        select: { id: true, name: true, email: true, avatarUrl: true, provider: true }
      }
    },
    orderBy: { joinedAt: 'asc' },
  });

  res.json(members);
}));

// POST /api/projects/:projectId/members - Add member to project
router.post('/', asyncHandler(async (req, res: Response) => {
  const { projectId } = req.params;
  const data = addMemberSchema.parse(req.body);

  // Check project exists
  const project = await prisma.project.findUnique({ where: { id: projectId } });
  if (!project) throw createError('Project not found', 404);

  // Check user exists
  const user = await prisma.user.findUnique({ where: { id: data.userId } });
  if (!user) throw createError('User not found', 404);

  // Check if already a member
  const existing = await prisma.projectMember.findUnique({
    where: { userId_projectId: { userId: data.userId, projectId } }
  });
  if (existing) throw createError('User is already a member', 409);

  // Only one OWNER per project
  if (data.role === 'OWNER') {
    const existingOwner = await prisma.projectMember.findFirst({
      where: { projectId, role: 'OWNER' }
    });
    if (existingOwner) throw createError('Project already has an owner', 400);
  }

  const member = await prisma.projectMember.create({
    data: { ...data, projectId },
    include: {
      user: { select: { id: true, name: true, email: true, avatarUrl: true } }
    }
  });

  res.status(201).json(member);
}));

// PATCH /api/projects/:projectId/members/:memberId - Update member role
router.patch('/:memberId', asyncHandler(async (req, res: Response) => {
  const { projectId, memberId } = req.params;
  const data = updateMemberSchema.parse(req.body);

  const member = await prisma.projectMember.findUnique({
    where: { id: memberId }
  });

  if (!member || member.projectId !== projectId) {
    throw createError('Member not found', 404);
  }

  // Only one OWNER per project
  if (data.role === 'OWNER') {
    const existingOwner = await prisma.projectMember.findFirst({
      where: { projectId, role: 'OWNER', id: { not: memberId } }
    });
    if (existingOwner) throw createError('Project already has an owner', 400);
  }

  const updated = await prisma.projectMember.update({
    where: { id: memberId },
    data: { role: data.role },
    include: {
      user: { select: { id: true, name: true, email: true, avatarUrl: true } }
    }
  });

  res.json(updated);
}));

// DELETE /api/projects/:projectId/members/:memberId - Remove member
router.delete('/:memberId', asyncHandler(async (req, res: Response) => {
  const { projectId, memberId } = req.params;

  const member = await prisma.projectMember.findUnique({
    where: { id: memberId }
  });

  if (!member || member.projectId !== projectId) {
    throw createError('Member not found', 404);
  }

  // Prevent removing the last OWNER
  if (member.role === 'OWNER') {
    const ownerCount = await prisma.projectMember.count({
      where: { projectId, role: 'OWNER' }
    });
    if (ownerCount <= 1) throw createError('Cannot remove the only owner', 400);
  }

  await prisma.projectMember.delete({ where: { id: memberId } });
  res.status(204).send();
}));

export default router;