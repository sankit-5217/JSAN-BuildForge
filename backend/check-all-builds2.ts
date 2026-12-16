import { PrismaClient } from '@prisma/client';

const prisma = new PrismaClient();

async function main() {
  const builds = await prisma.build.findMany({
    orderBy: { createdAt: 'asc' },
    take: 20,
  });
  console.log('All builds:', JSON.stringify(builds, null, 2));
}

main()
  .catch((e) => {
    console.error('Error:', e);
    process.exit(1);
  })
  .finally(async () => {
    await prisma.$disconnect();
  });