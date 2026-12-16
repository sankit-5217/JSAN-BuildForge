import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';

// Hoisted mocks - defined before any imports
const mockPrisma = vi.hoisted(() => ({
  build: {
    findMany: vi.fn(),
    findFirst: vi.fn(),
    findUnique: vi.fn(),
    update: vi.fn(),
    count: vi.fn(),
  },
  worker: {
    findMany: vi.fn(),
    findUnique: vi.fn(),
    update: vi.fn(),
    fields: {
      maxParallel: 'maxParallel',
    },
  },
}));

// Mock modules BEFORE importing
vi.mock('../lib/prisma', () => ({ prisma: mockPrisma }));

describe('BuildQueueProcessor', () => {
  let processor: any;
  let BuildQueueProcessorClass: any;

  beforeEach(async () => {
    vi.clearAllMocks();
    vi.resetModules();
    // Dynamic import to get fresh module with mocks applied
    const module = await import('./buildQueue');
    BuildQueueProcessorClass = module.BuildQueueProcessor;
    processor = new BuildQueueProcessorClass();
  });

  afterEach(() => {
    processor.stop();
  });

  describe('start/stop', () => {
    it('should start and stop without errors', () => {
      expect(() => processor.start()).not.toThrow();
      expect(() => processor.stop()).not.toThrow();
    });

    it('should not start twice', () => {
      processor.start();
      expect(() => processor.start()).not.toThrow();
      processor.stop();
    });
  });

  describe('processQueueOnce', () => {
    it('should not assign when no pending builds', async () => {
      mockPrisma.build.findMany.mockResolvedValue([]);
      mockPrisma.build.count.mockResolvedValue(0);

      await processor.processQueueOnce();

      expect(mockPrisma.build.findMany).toHaveBeenCalled();
    });

    it('should not assign when no available workers', async () => {
      // Mock the sequence of findMany calls:
      // 1st call: pending builds
      // 2nd call: orphaned builds (QUEUED with offline workers)
      // 3rd call: stuck builds (RUNNING with stale workers)
      mockPrisma.build.findMany
        .mockResolvedValueOnce([
          { id: 'build-1', projectId: 'proj-1', number: 1, status: 'PENDING', branch: 'main', commitSha: 'abc', trigger: 'MANUAL', triggeredById: 'user-1', queuedAt: new Date(), workerId: null, project: {} },
        ])
        .mockResolvedValueOnce([]) // no orphaned builds
        .mockResolvedValueOnce([]); // no stuck builds
      mockPrisma.worker.findMany.mockResolvedValue([]);

      await processor.processQueueOnce();

      expect(mockPrisma.worker.findMany).toHaveBeenCalled();
      expect(mockPrisma.build.update).not.toHaveBeenCalled();
    });

    it('should assign build to worker with lowest load', async () => {
      const pendingBuild = {
        id: 'build-1',
        projectId: 'proj-1',
        number: 1,
        status: 'PENDING',
        branch: 'main',
        commitSha: 'abc123',
        trigger: 'MANUAL',
        triggeredById: 'user-1',
        queuedAt: new Date(),
        workerId: null,
        project: {},
      };

      // Workers sorted by currentLoad asc (worker-2 has 0, worker-1 has 1)
      const workers = [
        { id: 'worker-2', name: 'Worker 2', status: 'ONLINE', currentLoad: 0, maxParallel: 2, capabilities: ['android'] },
        { id: 'worker-1', name: 'Worker 1', status: 'ONLINE', currentLoad: 1, maxParallel: 2, capabilities: ['android'] },
      ];

      // Mock the sequence of findMany calls:
      // 1st call: pending builds
      // 2nd call: orphaned builds
      // 3rd call: stuck builds
      mockPrisma.build.findMany
        .mockResolvedValueOnce([pendingBuild])
        .mockResolvedValueOnce([]) // no orphaned builds
        .mockResolvedValueOnce([]); // no stuck builds
      mockPrisma.worker.findMany.mockResolvedValue(workers);
      mockPrisma.build.update.mockResolvedValue({ ...pendingBuild, status: 'QUEUED', workerId: 'worker-2' });
      mockPrisma.worker.update.mockResolvedValue({ ...workers[0], currentLoad: 1 });

      await processor.processQueueOnce();

      expect(mockPrisma.build.update).toHaveBeenCalledWith({
        where: { id: 'build-1' },
        data: expect.objectContaining({
          status: 'QUEUED',
          workerId: 'worker-2',
        }),
      });
      expect(mockPrisma.worker.update).toHaveBeenCalledWith({
        where: { id: 'worker-2' },
        data: { currentLoad: { increment: 1 }, status: 'ONLINE' },
      });
    });
  });

  describe('requeueOrphanedBuilds (via processQueueOnce)', () => {
    it('should requeue builds with offline workers', async () => {
      const stuckBuild = {
        id: 'build-1',
        projectId: 'proj-1',
        number: 1,
        status: 'QUEUED',
        workerId: 'worker-1',
        logs: 'Building...',
        error: null,
        project: {},
      };

      const offlineWorker = {
        id: 'worker-1',
        status: 'OFFLINE',
      };

      // Mock the sequence of findMany calls:
      // 1st call: pending builds (empty)
      // 2nd call: orphaned builds (QUEUED with offline worker)
      // 3rd call: stuck builds (empty)
      mockPrisma.build.findMany
        .mockResolvedValueOnce([]) // pending builds
        .mockResolvedValueOnce([stuckBuild]) // orphaned builds
        .mockResolvedValueOnce([]); // stuck builds
      mockPrisma.worker.findMany.mockResolvedValue([]);
      mockPrisma.worker.findUnique.mockResolvedValue(offlineWorker);
      mockPrisma.build.update.mockResolvedValue({ ...stuckBuild, status: 'PENDING', workerId: null, queuedAt: null });
      mockPrisma.worker.update.mockResolvedValue({ ...offlineWorker, status: 'ONLINE' });

      await processor.processQueueOnce();

      // requeueOrphanedBuilds only sets status, workerId, queuedAt - no error field
      expect(mockPrisma.build.update).toHaveBeenCalledWith({
        where: { id: 'build-1' },
        data: expect.objectContaining({
          status: 'PENDING',
          workerId: null,
          queuedAt: null,
        }),
      });
    });
  });

  describe('checkStuckBuilds (via processQueueOnce)', () => {
    it('should not requeue builds with online workers', async () => {
      const runningBuild = {
        id: 'build-1',
        projectId: 'proj-1',
        number: 1,
        status: 'RUNNING',
        workerId: 'worker-1',
        logs: 'Building...',
        error: null,
        project: {},
      };

      const onlineWorker = {
        id: 'worker-1',
        status: 'ONLINE',
        lastSeen: new Date(),
      };

      // Mock the sequence of findMany calls:
      // 1st call: pending builds (empty)
      // 2nd call: orphaned builds (empty)
      // 3rd call: stuck builds - should be empty because worker lastSeen is recent
      mockPrisma.build.findMany
        .mockResolvedValueOnce([]) // pending builds
        .mockResolvedValueOnce([]) // orphaned builds
        .mockResolvedValueOnce([]); // stuck builds (none because worker is online)
      mockPrisma.worker.findMany.mockResolvedValue([]);
      mockPrisma.worker.findUnique.mockResolvedValue(onlineWorker);

      await processor.processQueueOnce();

      expect(mockPrisma.build.update).not.toHaveBeenCalled();
    });

    it('should requeue builds with stale worker heartbeat', async () => {
      const runningBuild = {
        id: 'build-1',
        projectId: 'proj-1',
        number: 1,
        status: 'RUNNING',
        workerId: 'worker-1',
        logs: 'Building...',
        error: null,
        project: {},
      };

      const staleWorker = {
        id: 'worker-1',
        status: 'ONLINE',
        lastSeen: new Date(Date.now() - 2 * 60 * 1000), // 2 minutes ago
      };

      // Mock the sequence of findMany calls:
      // 1st call: pending builds (empty)
      // 2nd call: orphaned builds (empty)
      // 3rd call: stuck builds (RUNNING with stale worker)
      mockPrisma.build.findMany
        .mockResolvedValueOnce([]) // pending builds
        .mockResolvedValueOnce([]) // orphaned builds
        .mockResolvedValueOnce([runningBuild]); // stuck builds
      mockPrisma.worker.findMany.mockResolvedValue([]);
      mockPrisma.worker.findUnique.mockResolvedValue(staleWorker);
      mockPrisma.build.update.mockResolvedValue({ ...runningBuild, status: 'PENDING', workerId: null });
      mockPrisma.worker.update.mockResolvedValue({ ...staleWorker, status: 'ONLINE' });

      await processor.processQueueOnce();

      // checkStuckBuilds sets error and appends to logs
      expect(mockPrisma.build.update).toHaveBeenCalledWith({
        where: { id: 'build-1' },
        data: expect.objectContaining({
          status: 'PENDING',
          workerId: null,
          error: 'Worker lost connection - build requeued',
        }),
      });
    });
  });
});