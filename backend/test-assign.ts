import { PrismaClient } from '@prisma/client';

const prisma = new PrismaClient();

async function main() {
  // Find a pending build
  const build = await prisma.build.findFirst({
    where: { status: 'PENDING', workerId: null },
    include: { project: true },
  });
  console.log('Build to assign:', build?.id, build?.number);

  // Find available worker
  const worker = await prisma.worker.findFirst({
    where: {
      status: 'ONLINE',
      currentLoad: { lt: prisma.worker.fields.maxParallel },
    },
    orderBy: { currentLoad: 'asc' },
  });
  console.log('Available worker:', worker?.id, worker?.name, worker?.currentLoad, worker?.maxParallel);

  if (!build || !worker) {
    console.log('No build or worker available');
    return;
  }

  try {
    // Assign build to worker
    console.log('Updating build...');
    const updatedBuild = await prisma.build.update({
      where: { id: build.id },
      data: {
        status: 'QUEUED',
        workerId: worker.id,
        queuedAt: new Date(),
      },
    });
    console.log('Build updated:', updatedBuild.status, updatedBuild.workerId, updatedBuild.queuedAt);

    // Increment worker load
    console.log('Incrementing worker load...');
    await prisma.worker.update({
      where: { id: worker.id },
      data: {
        currentLoad: { increment: 1 },
        status: worker.currentLoad + 1 >= worker.maxParallel ? 'BUSY' : 'ONLINE',
      },
    });
    console.log('Worker load incremented');

    // Verify
    const verifyBuild = await prisma.build.findUnique({ where: { id: build.id } });
    const verifyWorker = await prisma.worker.findUnique({ where: { id: worker.id } });
    console.log('Verified build:', verifyBuild?.status, verifyBuild?.workerId, verifyBuild?.queuedAt);
    console.log('Verified worker:', verifyWorker?.currentLoad, verifyWorker?.status);
  } catch (error) {
    console.error('Error:', error);
  }
}

main()
  .catch((e) => {
    console.error('Error:', e);
    process.exit(1);
  })
  .finally(async () => {
    await prisma.$disconnect();
  });