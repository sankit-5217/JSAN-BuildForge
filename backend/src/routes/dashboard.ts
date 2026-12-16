import { Router, Response, Request } from 'express';
import { prisma } from '../lib/prisma';
import { asyncHandler, createError } from '../lib/errors';
import { authenticate, authorizeProject, authorizeGlobal } from '../middleware/auth';

const router = Router();

// GET /api/dashboard/stats - Global dashboard stats (ADMIN only)
router.get('/stats', authenticate, asyncHandler(authorizeGlobal(['ADMIN'])), asyncHandler(async (req: Request, res: Response) => {
  const [
    totalProjects,
    activeProjects,
    totalBuilds,
    pendingBuilds,
    runningBuilds,
    successfulBuilds,
    failedBuilds,
    totalWorkers,
    onlineWorkers,
    totalArtifacts,
    totalArtifactSize,
  ] = await Promise.all([
    prisma.project.count({ where: { isActive: true } }),
    prisma.project.count({ where: { isActive: true } }),
    prisma.build.count(),
    prisma.build.count({ where: { status: 'PENDING' } }),
    prisma.build.count({ where: { status: 'RUNNING' } }),
    prisma.build.count({ where: { status: 'SUCCESS' } }),
    prisma.build.count({ where: { status: 'FAILED' } }),
    prisma.worker.count(),
    prisma.worker.count({ where: { status: 'ONLINE' } }),
    prisma.artifact.count(),
    prisma.artifact.aggregate({ _sum: { fileSize: true } }),
  ]);

  const successRate = totalBuilds > 0 ? ((successfulBuilds / totalBuilds) * 100).toFixed(1) : '0.0';
  const avgQueueTime = await getAverageQueueTime();
  const avgBuildDuration = await getAverageBuildDuration();

  res.json({
    projects: { total: totalProjects, active: activeProjects },
    builds: {
      total: totalBuilds,
      pending: pendingBuilds,
      running: runningBuilds,
      success: successfulBuilds,
      failed: failedBuilds,
      successRate: parseFloat(successRate),
      avgQueueTime,
      avgBuildDuration,
    },
    workers: { total: totalWorkers, online: onlineWorkers },
    artifacts: { total: totalArtifacts, totalSize: Number(totalArtifactSize._sum.fileSize || 0) },
  });
}));

// GET /api/dashboard/projects/:projectId/stats - Project-specific stats
router.get('/projects/:projectId/stats', authenticate, asyncHandler(authorizeProject(['OWNER', 'ADMIN', 'DEVELOPER', 'VIEWER'])), asyncHandler(async (req: Request, res: Response) => {
  const { projectId } = req.params;

  const [
    totalBuilds,
    pendingBuilds,
    runningBuilds,
    successfulBuilds,
    failedBuilds,
    totalArtifacts,
    totalArtifactSize,
    recentBuilds,
  ] = await Promise.all([
    prisma.build.count({ where: { projectId } }),
    prisma.build.count({ where: { projectId, status: 'PENDING' } }),
    prisma.build.count({ where: { projectId, status: 'RUNNING' } }),
    prisma.build.count({ where: { projectId, status: 'SUCCESS' } }),
    prisma.build.count({ where: { projectId, status: 'FAILED' } }),
    prisma.artifact.count({ where: { projectId } }),
    prisma.artifact.aggregate({ where: { projectId }, _sum: { fileSize: true } }),
    prisma.build.findMany({
      where: { projectId },
      orderBy: { createdAt: 'desc' },
      take: 10,
      include: {
        triggeredBy: { select: { id: true, name: true, email: true } },
        worker: { select: { id: true, name: true } },
        _count: { select: { artifacts: true } },
      },
    }),
  ]);

  const successRate = totalBuilds > 0 ? ((successfulBuilds / totalBuilds) * 100).toFixed(1) : '0.0';
  const avgQueueTime = await getAverageQueueTime(projectId);
  const avgBuildDuration = await getAverageBuildDuration(projectId);

  // Build success trend (last 30 days)
  const thirtyDaysAgo = new Date();
  thirtyDaysAgo.setDate(thirtyDaysAgo.getDate() - 30);

  const dailyStats = await prisma.$queryRaw`
    SELECT
      DATE("createdAt") as date,
      COUNT(*) as total,
      COUNT(CASE WHEN "status" = 'SUCCESS' THEN 1 END) as success,
      COUNT(CASE WHEN "status" = 'FAILED' THEN 1 END) as failed
    FROM "builds"
    WHERE "projectId" = ${projectId} AND "createdAt" >= ${thirtyDaysAgo}
    GROUP BY DATE("createdAt")
    ORDER BY DATE("createdAt") ASC
  ` as Array<{ date: Date; total: bigint; success: bigint; failed: bigint }>;

  res.json({
    builds: {
      total: totalBuilds,
      pending: pendingBuilds,
      running: runningBuilds,
      success: successfulBuilds,
      failed: failedBuilds,
      successRate: parseFloat(successRate),
      avgQueueTime,
      avgBuildDuration,
    },
    artifacts: { total: totalArtifacts, totalSize: Number(totalArtifactSize._sum.fileSize || 0) },
    recentBuilds,
    dailyTrend: dailyStats.map(d => ({
      date: d.date,
      total: Number(d.total),
      success: Number(d.success),
      failed: Number(d.failed),
    })),
  });
}));

// GET /api/dashboard/workers - Worker utilization (ADMIN only)
router.get('/workers', authenticate, asyncHandler(authorizeGlobal(['ADMIN'])), asyncHandler(async (req: Request, res: Response) => {
  const workers = await prisma.worker.findMany({
    include: {
      _count: { select: { builds: true } },
    },
    orderBy: { createdAt: 'desc' },
  });

  const workerUtilization = await Promise.all(workers.map(async (worker) => {
    const recentBuilds = await prisma.build.findMany({
      where: { workerId: worker.id },
      orderBy: { createdAt: 'desc' },
      take: 50,
      select: { status: true, duration: true, createdAt: true, finishedAt: true },
    });

    const completed = recentBuilds.filter(b => b.status === 'SUCCESS' || b.status === 'FAILED');
    const avgDuration = completed.length > 0
      ? completed.reduce((sum, b) => sum + (b.duration || 0), 0) / completed.length
      : 0;

    const lastWeekBuilds = recentBuilds.filter(b => {
      const weekAgo = new Date();
      weekAgo.setDate(weekAgo.getDate() - 7);
      return new Date(b.createdAt) >= weekAgo;
    });

    return {
      id: worker.id,
      name: worker.name,
      status: worker.status,
      capabilities: worker.capabilities,
      maxParallel: worker.maxParallel,
      currentLoad: worker.currentLoad,
      totalBuilds: worker._count.builds,
      recentBuilds: recentBuilds.length,
      completedBuilds: completed.length,
      avgDuration: Math.round(avgDuration),
      lastWeekBuilds: lastWeekBuilds.length,
      lastSeen: worker.lastSeen,
    };
  }));

  res.json(workerUtilization);
}));

// GET /api/dashboard/builds/trend - Build trend data (last 30 days)
router.get('/builds/trend', authenticate, asyncHandler(authorizeGlobal(['ADMIN'])), asyncHandler(async (req: Request, res: Response) => {
  const thirtyDaysAgo = new Date();
  thirtyDaysAgo.setDate(thirtyDaysAgo.getDate() - 30);

  const dailyStats = await prisma.$queryRaw`
    SELECT
      DATE("createdAt") as date,
      COUNT(*) as total,
      COUNT(CASE WHEN "status" = 'SUCCESS' THEN 1 END) as success,
      COUNT(CASE WHEN "status" = 'FAILED' THEN 1 END) as failed,
      AVG(CASE WHEN "duration" IS NOT NULL THEN "duration" END) as avg_duration
    FROM "builds"
    WHERE "createdAt" >= ${thirtyDaysAgo}
    GROUP BY DATE("createdAt")
    ORDER BY DATE("createdAt") ASC
  ` as Array<{ date: Date; total: bigint; success: bigint; failed: bigint; avg_duration: number | null }>;

  res.json(dailyStats.map(d => ({
    date: d.date,
    total: Number(d.total),
    success: Number(d.success),
    failed: Number(d.failed),
    avgDuration: d.avg_duration ? Math.round(d.avg_duration) : 0,
  })));
}));

// Helper functions
async function getAverageQueueTime(projectId?: string): Promise<number> {
  const where: any = { status: { in: ['SUCCESS', 'FAILED'] }, queuedAt: { not: null }, startedAt: { not: null } };
  if (projectId) where.projectId = projectId;

  const builds = await prisma.build.findMany({
    where,
    select: { queuedAt: true, startedAt: true },
    take: 100,
    orderBy: { createdAt: 'desc' },
  });

  if (builds.length === 0) return 0;

  const totalQueueTime = builds.reduce((sum, b) => {
    return sum + (new Date(b.startedAt!).getTime() - new Date(b.queuedAt!).getTime());
  }, 0);

  return Math.round(totalQueueTime / builds.length / 1000); // seconds
}

async function getAverageBuildDuration(projectId?: string): Promise<number> {
  const where: any = { status: { in: ['SUCCESS', 'FAILED'] }, duration: { not: null } };
  if (projectId) where.projectId = projectId;

  const result = await prisma.build.aggregate({
    where,
    _avg: { duration: true },
  });

  return Math.round(result._avg.duration || 0);
}

export default router;