import { PrismaClient } from '@prisma/client';

const prisma = new PrismaClient();

async function main() {
  console.log('🌱 Seeding database...');

  // Create demo user (dev1@buildforge.local) - OWNER role globally (ADMIN in enum)
  const demoUser = await prisma.user.upsert({
    where: { email: 'dev1@buildforge.local' },
    update: {},
    create: {
      email: 'dev1@buildforge.local',
      name: 'Anshul Saxena (Dev 1)',
      avatarUrl: null,
      role: 'ADMIN', // Global role - ADMIN is highest in Role enum
      provider: 'demo',
      providerId: 'demo-dev1',
    },
  });
  console.log('✅ Created demo user:', demoUser.email);

  // Create a second demo user for testing roles
  const devUser2 = await prisma.user.upsert({
    where: { email: 'dev2@buildforge.local' },
    update: {},
    create: {
      email: 'dev2@buildforge.local',
      name: 'Test Developer',
      avatarUrl: null,
      role: 'DEVELOPER',
      provider: 'demo',
      providerId: 'demo-dev2',
    },
  });
  console.log('✅ Created demo user:', devUser2.email);

  const viewerUser = await prisma.user.upsert({
    where: { email: 'viewer@buildforge.local' },
    update: {},
    create: {
      email: 'viewer@buildforge.local',
      name: 'Test Viewer',
      avatarUrl: null,
      role: 'VIEWER',
      provider: 'demo',
      providerId: 'demo-viewer',
    },
  });
  console.log('✅ Created demo user:', viewerUser.email);

  // Create a demo project
  const demoProject = await prisma.project.upsert({
    where: { slug: 'demo-project' },
    update: {},
    create: {
      name: 'Demo Project',
      slug: 'demo-project',
      description: 'Demo project for testing BuildForge',
      repository: 'https://github.com/demo/demo-project',
      branch: 'main',
      isActive: true,
    },
  });
  console.log('✅ Created demo project:', demoProject.name);

  // Add demo user as OWNER of the project
  await prisma.projectMember.upsert({
    where: {
      userId_projectId: {
        userId: demoUser.id,
        projectId: demoProject.id,
      },
    },
    update: { role: 'OWNER' },
    create: {
      userId: demoUser.id,
      projectId: demoProject.id,
      role: 'OWNER',
    },
  });
  console.log('✅ Added demo user as OWNER to project');

  // Add dev2 as DEVELOPER
  await prisma.projectMember.upsert({
    where: {
      userId_projectId: {
        userId: devUser2.id,
        projectId: demoProject.id,
      },
    },
    update: { role: 'DEVELOPER' },
    create: {
      userId: devUser2.id,
      projectId: demoProject.id,
      role: 'DEVELOPER',
    },
  });
  console.log('✅ Added dev2 as DEVELOPER to project');

  // Add viewer as VIEWER
  await prisma.projectMember.upsert({
    where: {
      userId_projectId: {
        userId: viewerUser.id,
        projectId: demoProject.id,
      },
    },
    update: { role: 'VIEWER' },
    create: {
      userId: viewerUser.id,
      projectId: demoProject.id,
      role: 'VIEWER',
    },
  });
  console.log('✅ Added viewer as VIEWER to project');

  // Create a demo worker
  const demoWorker = await prisma.worker.upsert({
    where: { name: 'demo-worker-1' },
    update: {},
    create: {
      name: 'demo-worker-1',
      status: 'ONLINE',
      capabilities: ['android'],
      maxParallel: 2,
      currentLoad: 0,
    },
  });
  console.log('✅ Created demo worker:', demoWorker.name);

  console.log('🎉 Seeding completed!');
}

main()
  .catch((e) => {
    console.error('❌ Seeding failed:', e);
    process.exit(1);
  })
  .finally(async () => {
    await prisma.$disconnect();
  });