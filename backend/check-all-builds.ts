import { PrismaClient } from '@prisma/client';

const prisma = new PrismaClient();

async function main() {
  const builds = await prisma.build.findMany({
    where: { status: { in: ['PENDING', 'QUEUED', 'RUNNING'] } },
    orderBy: { createdAt: 'asc' },
  });
  console.log('Active builds:', JSON.stringify(builds, null, 2));

  const workers = await prisma.worker.findMany();
  console.log('Workers:', JSON.stringify(workers, null, 2));
}

main()
  .catch((e) => {
    console.error('Error:', e);
    process.exit(1);
  })
  .finally(async () => {
    await prisma.$disconnect();
  });