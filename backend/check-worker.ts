import { PrismaClient } from '@prisma/client';

const prisma = new PrismaClient();

async function main() {
  const workers = await prisma.worker.findMany();
  console.log('Workers:', JSON.stringify(workers, null, 2));

  const builds = await prisma.build.findMany({
    where: { status: 'PENDING' },
    take: 10,
  });
  console.log('Pending builds:', JSON.stringify(builds, null, 2));
}

main()
  .catch((e) => {
    console.error('Error:', e);
    process.exit(1);
  })
  .finally(async () => {
    await prisma.$disconnect();
  });