import { beforeAll, afterAll } from 'vitest';
import { prisma } from '../lib/prisma';

// Global test timeout
vi.setConfig({ testTimeout: 10000 });

// Cleanup after all tests
afterAll(async () => {
  await prisma.$disconnect();
});