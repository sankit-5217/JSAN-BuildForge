import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import request from 'supertest';
import express from 'express';
import { ZodError } from 'zod';

// Hoisted mocks - defined before any imports
const mockPrisma = vi.hoisted(() => ({
  user: {
    findUnique: vi.fn(),
    findMany: vi.fn(),
    count: vi.fn(),
    update: vi.fn(),
    delete: vi.fn(),
  },
  projectMember: {
    findMany: vi.fn(),
  },
  project: {
    count: vi.fn(),
  },
  build: {
    count: vi.fn(),
  },
  apiKey: {
    create: vi.fn(),
    findMany: vi.fn(),
    delete: vi.fn(),
  },
}));

const mockAuthService = vi.hoisted(() => ({
  verifyEntraToken: vi.fn().mockResolvedValue(null), // Return null for invalid tokens
  getOrCreateUserFromEntra: vi.fn().mockResolvedValue({
    user: {
      id: 'entra-user-id',
      email: 'entra@buildforge.local',
      name: 'Entra User',
      role: 'DEVELOPER',
      avatarUrl: null,
    },
    isNew: true,
  }),
  generateJwtToken: vi.fn().mockReturnValue('mock-jwt-token'),
  verifyJwtToken: vi.fn().mockReturnValue({
    sub: 'test-user-id',
    email: 'test@buildforge.local',
    name: 'Test User',
    roles: ['ADMIN'],
  }),
}));

const mockAuthenticate = vi.hoisted(() => vi.fn((req: any, res: any, next: any) => {
  req.user = { id: 'test-user-id', email: 'test@buildforge.local', name: 'Test User', role: 'ADMIN' };
  next();
}));

const mockAuthorizeGlobal = vi.hoisted(() => vi.fn((roles: string[]) => (req: any, res: any, next: any) => next()));

// Mock modules BEFORE importing routes
vi.mock('../lib/prisma', () => ({ prisma: mockPrisma }));
vi.mock('../services/auth', () => mockAuthService);
vi.mock('../middleware/auth', () => ({
  authenticate: mockAuthenticate,
  authorizeGlobal: mockAuthorizeGlobal,
}));

// Now import routes after mocks are set up
let authRoutes: any;
let app: any;

beforeEach(async () => {
  vi.clearAllMocks();
  // Reset modules and re-import to pick up fresh mocks
  vi.resetModules();

  const routesModule = await import('./auth');
  authRoutes = routesModule.default;

  app = express();
  app.use(express.json());
  // Apply authenticate middleware like the real app does
  app.use('/api/auth', mockAuthenticate, authRoutes);

  // Add error handler for Zod validation errors and AppError (like the real app)
  app.use((err: any, req: any, res: any, next: any) => {
    if (err instanceof ZodError) {
      return res.status(400).json({ error: 'Validation failed', issues: err.errors });
    }
    // Check for AppError by name (avoids module caching issues)
    if (err?.name === 'AppError' && typeof err.statusCode === 'number') {
      return res.status(err.statusCode).json({
        error: err.message,
        code: err.code,
      });
    }
    console.error('Error:', err);
    res.status(500).json({ error: 'Internal server error' });
  });
});

afterEach(() => {
  vi.resetModules();
});

describe('Auth API', () => {
  describe('POST /api/auth/entra', () => {
    it('should return 400 without access token', async () => {
      await request(app)
        .post('/api/auth/entra')
        .send({})
        .expect(400);
    });

    it('should login with demo token dev1', async () => {
      const mockUser = {
        id: 'dev1-id',
        email: 'dev1@buildforge.local',
        name: 'Dev One',
        role: 'ADMIN',
        avatarUrl: null,
      };

      mockPrisma.user.findUnique.mockResolvedValue(mockUser);
      mockPrisma.projectMember.findMany.mockResolvedValue([
        { projectId: 'proj-1', role: 'OWNER', project: { id: 'proj-1', name: 'Demo Project', slug: 'demo-project' } },
      ]);

      const response = await request(app)
        .post('/api/auth/entra')
        .send({ accessToken: 'demo_token_dev1' })
        .expect(200);

      expect(response.body.token).toBe('mock-jwt-token');
      expect(response.body.user.email).toBe('dev1@buildforge.local');
      expect(response.body.user.role).toBe('ADMIN');
      expect(response.body.user.projectRoles['proj-1']).toBe('OWNER');
    });

    it('should login with demo token dev2', async () => {
      const mockUser = {
        id: 'dev2-id',
        email: 'dev2@buildforge.local',
        name: 'Test Developer',
        role: 'DEVELOPER',
        avatarUrl: null,
      };

      mockPrisma.user.findUnique.mockResolvedValue(mockUser);
      mockPrisma.projectMember.findMany.mockResolvedValue([]);

      const response = await request(app)
        .post('/api/auth/entra')
        .send({ accessToken: 'demo_token_dev2' })
        .expect(200);

      expect(response.body.user.role).toBe('DEVELOPER');
    });

    it('should login with demo token viewer', async () => {
      const mockUser = {
        id: 'viewer-id',
        email: 'viewer@buildforge.local',
        name: 'Test Viewer',
        role: 'VIEWER',
        avatarUrl: null,
      };

      mockPrisma.user.findUnique.mockResolvedValue(mockUser);
      mockPrisma.projectMember.findMany.mockResolvedValue([]);

      const response = await request(app)
        .post('/api/auth/entra')
        .send({ accessToken: 'demo_token_viewer' })
        .expect(200);

      expect(response.body.user.role).toBe('VIEWER');
    });

    it('should return 401 for unknown demo token', async () => {
      // Unknown demo token falls through to Entra verification which returns 401
      await request(app)
        .post('/api/auth/entra')
        .send({ accessToken: 'demo_token_unknown' })
        .expect(401);
    });
  });

  describe('POST /api/auth/refresh', () => {
    it('should refresh token', async () => {
      mockPrisma.user.findUnique.mockResolvedValue({
        id: 'test-user-id',
        email: 'test@buildforge.local',
        name: 'Test User',
        role: 'ADMIN',
        avatarUrl: null,
        projects: [], // Include empty projects array for the include relation
      });

      const response = await request(app)
        .post('/api/auth/refresh')
        .set('Authorization', 'Bearer valid-token')
        .expect(200);

      expect(response.body.token).toBe('mock-jwt-token');
    });
  });

  describe('GET /api/auth/me', () => {
    it('should return current user profile', async () => {
      const mockUser = {
        id: 'test-user-id',
        email: 'test@buildforge.local',
        name: 'Test User',
        avatarUrl: null,
        role: 'ADMIN',
        createdAt: new Date(),
        updatedAt: new Date(),
        projects: [], // Include empty projects array for the include relation
      };

      mockPrisma.user.findUnique.mockResolvedValue(mockUser);

      const response = await request(app)
        .get('/api/auth/me')
        .set('Authorization', 'Bearer valid-token')
        .expect(200);

      expect(response.body.id).toBe('test-user-id');
      expect(response.body.email).toBe('test@buildforge.local');
    });
  });

  describe('Admin endpoints', () => {
    describe('GET /api/auth/users', () => {
      it('should return paginated users', async () => {
        mockPrisma.user.findMany.mockResolvedValue([
          { id: 'user-1', email: 'user1@test.com', name: 'User 1', avatarUrl: null, provider: 'entra', providerId: '1', role: 'DEVELOPER', createdAt: new Date(), updatedAt: new Date() },
        ]);
        mockPrisma.user.count.mockResolvedValue(1);
        mockPrisma.project.count.mockResolvedValue(2);
        mockPrisma.build.count.mockResolvedValue(5);

        const response = await request(app)
          .get('/api/auth/users')
          .set('Authorization', 'Bearer admin-token')
          .expect(200);

        expect(response.body.users).toHaveLength(1);
        expect(response.body.total).toBe(1);
      });
    });

    describe('POST /api/auth/api-keys', () => {
      it('should create API key', async () => {
        mockPrisma.apiKey.create.mockResolvedValue({
          id: 'key-1',
          name: 'Test Key',
          prefix: 'bf_abc12345',
          keyHash: 'hashed-key',
          lastUsedAt: null,
          createdAt: new Date(),
          expiresAt: null,
        });

        const response = await request(app)
          .post('/api/auth/api-keys')
          .set('Authorization', 'Bearer admin-token')
          .send({ name: 'Test Key' })
          .expect(201);

        expect(response.body.key).toMatch(/^bf_[a-zA-Z0-9]{64}$/);
        expect(response.body.prefix).toMatch(/^bf_[a-zA-Z0-9]{8}$/);
      });
    });
  });
});