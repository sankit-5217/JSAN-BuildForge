import { Router, Response, Request } from 'express';
import { z } from 'zod';
import { prisma } from '../lib/prisma';
import { asyncHandler, createError } from '../lib/errors';
import { verifyEntraToken, getOrCreateUserFromEntra, generateJwtToken, verifyJwtToken, TokenPayload } from '../services/auth';
import { authenticate, authorizeGlobal } from '../middleware/auth';

const router = Router();

// POST /api/auth/entra - Exchange Entra ID token for JWT
router.post('/entra', asyncHandler(async (req: Request, res: Response) => {
  const { accessToken } = req.body;

  if (!accessToken) {
    throw createError('Access token required', 400);
  }

  // Demo tokens for development
  const demoTokens: Record<string, string> = {
    'demo_token_dev1': 'dev1@buildforge.local',
    'demo_token_dev2': 'dev2@buildforge.local',
    'demo_token_viewer': 'viewer@buildforge.local',
  };

  if (demoTokens[accessToken]) {
    const user = await prisma.user.findUnique({
      where: { email: demoTokens[accessToken] },
    });

    if (!user) {
      throw createError('Demo user not found', 404);
    }

    const token = generateJwtToken({
      sub: user.id,
      email: user.email,
      name: user.name || '',
      roles: [user.role],
    });

    const memberships = await prisma.projectMember.findMany({
      where: { userId: user.id },
      include: { project: { select: { id: true, name: true, slug: true } } },
    });

    const projectRoles: Record<string, string> = {};
    memberships.forEach(m => {
      projectRoles[m.projectId] = m.role;
    });

    return res.json({
      token,
      user: {
        id: user.id,
        email: user.email,
        name: user.name,
        avatarUrl: user.avatarUrl,
        role: user.role,
        projectRoles,
      },
      isNew: false,
    });
  }

  // Verify token with Entra ID
  const claims = await verifyEntraToken(accessToken);
  if (!claims) {
    throw createError('Invalid Entra token', 401);
  }

  // Get or create user
  const { user, isNew } = await getOrCreateUserFromEntra(claims);

  // Generate JWT
  const token = generateJwtToken({
    sub: user.id,
    email: user.email,
    name: user.name || '',
    roles: [user.role],
  });

  // Get user's project memberships
  const memberships = await prisma.projectMember.findMany({
    where: { userId: user.id },
    include: { project: { select: { id: true, name: true, slug: true } } },
  });

  const projectRoles: Record<string, string> = {};
  memberships.forEach(m => {
    projectRoles[m.projectId] = m.role;
  });

  res.json({
    token,
    user: {
      id: user.id,
      email: user.email,
      name: user.name,
      avatarUrl: user.avatarUrl,
      role: user.role,
      projectRoles,
    },
    isNew,
  });
}));

// POST /api/auth/refresh - Refresh JWT token
router.post('/refresh', authenticate, asyncHandler(async (req: Request, res: Response) => {
  const user = await prisma.user.findUnique({
    where: { id: req.user!.id },
    include: { projects: { include: { project: { select: { id: true, name: true, slug: true } } } } },
  });

  if (!user) {
    throw createError('User not found', 404);
  }

  const projectRoles: Record<string, string> = {};
  user.projects.forEach(m => {
    projectRoles[m.projectId] = m.role;
  });

  const token = generateJwtToken({
    sub: user.id,
    email: user.email,
    name: user.name || '',
    roles: [user.role],
  });

  res.json({
    token,
    user: {
      id: user.id,
      email: user.email,
      name: user.name,
      avatarUrl: user.avatarUrl,
      role: user.role,
      projectRoles,
    },
  });
}));

// GET /api/auth/me - Get current user
router.get('/me', authenticate, asyncHandler(async (req: Request, res: Response) => {
  const user = await prisma.user.findUnique({
    where: { id: req.user!.id },
    include: { projects: { include: { project: { select: { id: true, name: true, slug: true } } } } },
  });

  if (!user) {
    throw createError('User not found', 404);
  }

  const projectRoles: Record<string, string> = {};
  user.projects.forEach(m => {
    projectRoles[m.projectId] = m.role;
  });

  res.json({
    id: user.id,
    email: user.email,
    name: user.name,
    avatarUrl: user.avatarUrl,
    role: user.role,
    projectRoles,
    createdAt: user.createdAt,
    updatedAt: user.updatedAt,
  });
}));

// PUT /api/auth/me - Update current user profile
router.put('/me', authenticate, asyncHandler(async (req: Request, res: Response) => {
  const { name, avatarUrl } = req.body;

  const user = await prisma.user.update({
    where: { id: req.user!.id },
    data: { name, avatarUrl },
    include: { projects: { include: { project: { select: { id: true, name: true, slug: true } } } } },
  });

  const projectRoles: Record<string, string> = {};
  user.projects.forEach(m => {
    projectRoles[m.projectId] = m.role;
  });

  res.json({
    id: user.id,
    email: user.email,
    name: user.name,
    avatarUrl: user.avatarUrl,
    role: user.role,
    projectRoles,
  });
}));

// GET /api/auth/users - List users (admin only)
router.get('/users', authenticate, authorizeGlobal(['ADMIN']), asyncHandler(async (req: Request, res: Response) => {
  const { limit = '50', offset = '0', search } = req.query;

  const where: any = {};
  if (search) {
    where.OR = [
      { email: { contains: search as string, mode: 'insensitive' } },
      { name: { contains: search as string, mode: 'insensitive' } },
    ];
  }

  const [users, total] = await Promise.all([
    prisma.user.findMany({
      where,
      select: {
        id: true,
        email: true,
        name: true,
        avatarUrl: true,
        role: true,
        provider: true,
        createdAt: true,
        updatedAt: true,
        _count: { select: { projects: true, builds: true } },
      },
      orderBy: { createdAt: 'desc' },
      take: parseInt(limit as string, 10),
      skip: parseInt(offset as string, 10),
    }),
    prisma.user.count({ where }),
  ]);

  res.json({ users, total, limit: parseInt(limit as string, 10), offset: parseInt(offset as string, 10) });
}));

// PUT /api/auth/users/:id/role - Update user global role (admin only)
router.put('/users/:id/role', authenticate, authorizeGlobal(['ADMIN']), asyncHandler(async (req: Request, res: Response) => {
  const { id } = req.params;
  const { role } = req.body;

  if (!['ADMIN', 'DEVELOPER', 'VIEWER'].includes(role)) {
    throw createError('Invalid role', 400);
  }

  const user = await prisma.user.update({
    where: { id },
    data: { role },
    select: { id: true, email: true, name: true, role: true },
  });

  res.json(user);
}));

// DELETE /api/auth/users/:id - Delete user (admin only)
router.delete('/users/:id', authenticate, authorizeGlobal(['ADMIN']), asyncHandler(async (req: Request, res: Response) => {
  const { id } = req.params;

  if (id === req.user!.id) {
    throw createError('Cannot delete yourself', 400);
  }

  await prisma.user.delete({ where: { id } });
  res.status(204).send();
}));

// POST /api/auth/api-keys - Create API key for current user
router.post('/api-keys', authenticate, asyncHandler(async (req: Request, res: Response) => {
  const { name } = req.body;

  if (!name) {
    throw createError('API key name required', 400);
  }

  const apiKey = `bf_${require('crypto').randomBytes(32).toString('hex')}`;
  const keyHash = require('crypto').createHash('sha256').update(apiKey).digest('hex');

  const key = await prisma.apiKey.create({
    data: {
      userId: req.user!.id,
      name,
      keyHash,
      prefix: apiKey.slice(0, 8),
    },
    select: { id: true, name: true, prefix: true, createdAt: true },
  });

  // Return full key only once
  res.status(201).json({ ...key, key: apiKey });
}));

// GET /api/auth/api-keys - List user's API keys
router.get('/api-keys', authenticate, asyncHandler(async (req: Request, res: Response) => {
  const keys = await prisma.apiKey.findMany({
    where: { userId: req.user!.id },
    select: { id: true, name: true, prefix: true, lastUsedAt: true, createdAt: true, expiresAt: true },
    orderBy: { createdAt: 'desc' },
  });

  res.json({ keys });
}));

// DELETE /api/auth/api-keys/:id - Delete API key
router.delete('/api-keys/:id', authenticate, asyncHandler(async (req: Request, res: Response) => {
  const { id } = req.params;

  await prisma.apiKey.delete({
    where: { id, userId: req.user!.id },
  });

  res.status(204).send();
}));

export default router;