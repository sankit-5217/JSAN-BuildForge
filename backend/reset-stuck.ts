import { PrismaClient } from '@prisma/client';

const prisma = new PrismaClient();

async function main() {
  // Reset stuck builds to PENDING with no worker
  const resetBuilds = await prisma.build.updateMany({
    where: {
      status: { in: ['PENDING', 'QUEUED', 'RUNNING'] },
      workerId: { not: null },
    },
    data: {
      status: 'PENDING',
      workerId: null,
      queuedAt: null,
      startedAt: null,
    },
  });
  console.log(`Reset ${resetBuilds.count} stuck builds`);

  // Reset all workers to ONLINE with currentLoad = 0
  const resetWorkers = await prisma.worker.updateMany({
    where: {},
    data: {
      status: 'ONLINE',
      currentLoad: 0,
    },
  });
  console.log(`Reset ${resetWorkers.count} workers to ONLINE with load 0`);

  // Verify
  const workers = await prisma.worker.findMany();
  console.log('Workers after reset:', JSON.stringify(workers, null, 2));

  const builds = await prisma.build.findMany({
    where: { status: 'PENDING' },
    take: 10,
  });
  console.log('Pending builds after reset:', JSON.stringify(builds, null, 2));
}

main()
  .catch((e) => {
    console.error('Error:', e);
    process.exit(1);
  })
  .finally(async () => {
    await prisma.$disconnect();
  });