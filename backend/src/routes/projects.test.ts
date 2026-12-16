import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import request from 'supertest';
import express from 'express';
import { ZodError } from 'zod';

// Hoisted mocks - defined before any imports
const mockPrisma = vi.hoisted(() => ({
  project: {
    findMany: vi.fn(),
    findFirst: vi.fn(),
    findUnique: vi.fn(),
    create: vi.fn(),
    update: vi.fn(),
    count: vi.fn(),
  },
  projectMember: {
    findMany: vi.fn(),
  },
}));

const mockAuthenticate = vi.hoisted(() => vi.fn((req: any, res: any, next: any) => {
  req.user = { id: 'test-user-id', email: 'test@buildforge.local', name: 'Test User', role: 'ADMIN' };
  next();
}));

const mockAuthorizeGlobal = vi.hoisted(() => vi.fn((roles: string[]) => (req: any, res: any, next: any) => next()));

// Mock modules BEFORE importing routes
vi.mock('../lib/prisma', () => ({ prisma: mockPrisma }));
vi.mock('../middleware/auth', () => ({
  authenticate: mockAuthenticate,
  authorizeGlobal: mockAuthorizeGlobal,
}));

// Now import routes after mocks are set up
let projectRoutes: any;
let app: any;

beforeEach(async () => {
  vi.clearAllMocks();
  // Reset modules and re-import to pick up fresh mocks
  vi.resetModules();

  const routesModule = await import('./projects');
  projectRoutes = routesModule.default;

  app = express();
  app.use(express.json());
  // Apply authenticate middleware like the real app does
  app.use('/api/projects', mockAuthenticate, projectRoutes);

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

describe('Projects API', () => {
  describe('GET /api/projects', () => {
    it('should return user projects', async () => {
      const mockProjects = [
        { id: 'proj-1', name: 'Project 1', slug: 'project-1', isActive: true, _count: { builds: 5, members: 3 } },
        { id: 'proj-2', name: 'Project 2', slug: 'project-2', isActive: true, _count: { builds: 2, members: 1 } },
      ];

      mockPrisma.projectMember.findMany.mockResolvedValue(
        mockProjects.map(p => ({ project: p }))
      );

      const response = await request(app)
        .get('/api/projects')
        .set('Authorization', 'Bearer test-token')
        .expect(200);

      expect(response.body).toHaveLength(2);
      expect(response.body[0].name).toBe('Project 1');
    });

    it('should return empty array when user has no projects', async () => {
      mockPrisma.projectMember.findMany.mockResolvedValue([]);

      const response = await request(app)
        .get('/api/projects')
        .set('Authorization', 'Bearer test-token')
        .expect(200);

      expect(response.body).toEqual([]);
    });
  });

  describe('GET /api/projects/:id', () => {
    it('should return project by id', async () => {
      const mockProject = {
        id: 'proj-1',
        name: 'Project 1',
        slug: 'project-1',
        isActive: true,
        members: [{ userId: 'test-user-id', role: 'OWNER' }],
        _count: { builds: 5, artifacts: 3 },
      };

      mockPrisma.project.findFirst.mockResolvedValue(mockProject);

      const response = await request(app)
        .get('/api/projects/proj-1')
        .set('Authorization', 'Bearer test-token')
        .expect(200);

      expect(response.body.name).toBe('Project 1');
    });

    it('should return 404 for non-existent project', async () => {
      mockPrisma.project.findFirst.mockResolvedValue(null);

      await request(app)
        .get('/api/projects/non-existent')
        .set('Authorization', 'Bearer test-token')
        .expect(404);
    });
  });

  describe('POST /api/projects', () => {
    it('should create project and add creator as owner', async () => {
      const newProject = {
        id: 'new-proj',
        name: 'New Project',
        slug: 'new-project',
        description: 'Test project',
        repository: null,
        branch: 'main',
        isActive: true,
        createdAt: new Date(),
        updatedAt: new Date(),
      };

      mockPrisma.project.findUnique.mockResolvedValue(null);
      mockPrisma.project.create.mockResolvedValue({
        ...newProject,
        members: [{ userId: 'test-user-id', role: 'OWNER', user: { id: 'test-user-id', name: 'Test User', email: 'test@buildforge.local', avatarUrl: null } }],
      });

      const response = await request(app)
        .post('/api/projects')
        .set('Authorization', 'Bearer test-token')
        .send({
          name: 'New Project',
          slug: 'new-project',
          description: 'Test project',
        })
        .expect(201);

      expect(response.body.name).toBe('New Project');
      expect(response.body.members[0].role).toBe('OWNER');
    });

    it('should return 409 for duplicate slug', async () => {
      mockPrisma.project.findUnique.mockResolvedValue({ id: 'existing' });

      await request(app)
        .post('/api/projects')
        .set('Authorization', 'Bearer test-token')
        .send({
          name: 'New Project',
          slug: 'existing-slug',
        })
        .expect(409);
    });

    it('should validate required fields', async () => {
      await request(app)
        .post('/api/projects')
        .set('Authorization', 'Bearer test-token')
        .send({})
        .expect(400);
    });
  });

  describe('PATCH /api/projects/:id', () => {
    it('should update project', async () => {
      const updatedProject = {
        id: 'proj-1',
        name: 'Updated Project',
        slug: 'project-1',
        description: 'Updated description',
        repository: null,
        branch: 'main',
        isActive: true,
        createdAt: new Date(),
        updatedAt: new Date(),
      };

      mockPrisma.project.update.mockResolvedValue(updatedProject);

      const response = await request(app)
        .patch('/api/projects/proj-1')
        .set('Authorization', 'Bearer test-token')
        .send({ name: 'Updated Project', description: 'Updated description' })
        .expect(200);

      expect(response.body.name).toBe('Updated Project');
    });
  });

  describe('DELETE /api/projects/:id', () => {
    it('should soft delete project', async () => {
      mockPrisma.project.update.mockResolvedValue({ id: 'proj-1', isActive: false });

      await request(app)
        .delete('/api/projects/proj-1')
        .set('Authorization', 'Bearer test-token')
        .expect(204);

      expect(mockPrisma.project.update).toHaveBeenCalledWith({
        where: { id: 'proj-1' },
        data: { isActive: false },
      });
    });
  });
});