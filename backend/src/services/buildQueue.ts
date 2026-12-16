import { prisma } from '../lib/prisma';
import { Build, Worker } from '@prisma/client';

// Build queue processor - runs periodically to assign builds to workers
export class BuildQueueProcessor {
  private interval: NodeJS.Timeout | null = null;
  private isRunning = false;
  private readonly POLL_INTERVAL = 5000; // 5 seconds

  start() {
    if (this.interval) return;
    console.log('[BuildQueue] Starting build queue processor...');

    this.interval = setInterval(() => this.processQueue(), this.POLL_INTERVAL);
    // Run immediately on start
    this.processQueue();
  }

  stop() {
    if (this.interval) {
      clearInterval(this.interval);
      this.interval = null;
      console.log('[BuildQueue] Build queue processor stopped');
    }
  }

  // Public method for testing - runs one queue processing cycle
  async processQueueOnce() {
    return this.processQueue();
  }

  private async processQueue() {
    if (this.isRunning) return;
    this.isRunning = true;

    try {
      // Find PENDING builds that don't have a worker assigned
      const pendingBuilds = await prisma.build.findMany({
        where: {
          status: 'PENDING',
          workerId: null,
        },
        include: {
          project: true,
        },
        orderBy: { createdAt: 'asc' }, // FIFO queue
      });

      for (const build of pendingBuilds) {
        await this.assignBuildToWorker(build);
      }

      // Also check for QUEUED builds whose worker went offline
      await this.requeueOrphanedBuilds();

      // Check for stuck RUNNING builds (worker heartbeat missed)
      await this.checkStuckBuilds();

    } catch (error) {
      console.error('[BuildQueue] Error processing queue:', error);
    } finally {
      this.isRunning = false;
    }
  }

  private async assignBuildToWorker(build: Build & { project: any }) {
    // Find available workers (ONLINE, not at max capacity)
    const availableWorkers = await prisma.worker.findMany({
      where: {
        status: 'ONLINE',
        currentLoad: { lt: prisma.worker.fields.maxParallel }, // currentLoad < maxParallel
      },
      orderBy: { currentLoad: 'asc' }, // Least loaded first
    });

    console.log(`[BuildQueue] Checking build #${build.number}, found ${availableWorkers.length} available workers`);

    if (availableWorkers.length === 0) {
      console.log(`[BuildQueue] No available workers for build #${build.number}`);
      return;
    }

    // Select worker (least loaded, could add capability matching here)
    const worker = availableWorkers[0];
    console.log(`[BuildQueue] Selected worker ${worker.name} (${worker.id}) for build #${build.number}, currentLoad: ${worker.currentLoad}, maxParallel: ${worker.maxParallel}`);

    try {
      // Assign build to worker
      console.log(`[BuildQueue] Updating build #${build.number} to QUEUED with workerId ${worker.id}`);
      const updatedBuild = await prisma.build.update({
        where: { id: build.id },
        data: {
          status: 'QUEUED',
          workerId: worker.id,
          queuedAt: new Date(),
        } as any,
      });
      console.log(`[BuildQueue] Build update result: status=${updatedBuild.status}, workerId=${updatedBuild.workerId}, queuedAt=${updatedBuild.queuedAt}`);

      // Increment worker load
      console.log(`[BuildQueue] Incrementing worker ${worker.name} load from ${worker.currentLoad} to ${worker.currentLoad + 1}`);
      await prisma.worker.update({
        where: { id: worker.id },
        data: {
          currentLoad: { increment: 1 },
          status: worker.currentLoad + 1 >= worker.maxParallel ? 'BUSY' : 'ONLINE',
        },
      });

      console.log(`[BuildQueue] Assigned build #${build.number} to worker ${worker.name} (${worker.id})`);

      // Start build execution simulation
      this.simulateBuildExecution(build.id, worker.id);
    } catch (error) {
      console.error(`[BuildQueue] Failed to assign build #${build.number}:`, error);
    }
  }

  private async simulateBuildExecution(buildId: string, workerId: string) {
    // This simulates a worker picking up and executing the build
    // In production, this would be triggered by the worker via API call

    setTimeout(async () => {
      try {
        // Check if build still exists and is QUEUED
        const build = await prisma.build.findUnique({
          where: { id: buildId },
        });

        if (!build || build.status !== 'QUEUED' || build.workerId !== workerId) {
          return; // Build was cancelled or reassigned
        }

        // Update to RUNNING
        await prisma.build.update({
          where: { id: buildId },
          data: {
            status: 'RUNNING',
            startedAt: new Date(),
            logs: 'Build started on worker\nCloning repository...\n',
          },
        });

        // Update worker status to BUSY
        await prisma.worker.update({
          where: { id: workerId },
          data: { status: 'BUSY' },
        });

        // Simulate build steps with log updates
        const steps = [
          'Installing dependencies...\n',
          'Running linting...\n',
          'Running tests...\n',
          'Building application...\n',
          'Generating artifacts...\n',
        ];

        let logs = 'Build started on worker\nCloning repository...\n';

        // Send periodic heartbeats to keep worker alive
        const heartbeatInterval = setInterval(async () => {
          await prisma.worker.update({
            where: { id: workerId },
            data: { lastSeen: new Date() },
          }).catch(() => {});
        }, 10000);

        for (const step of steps) {
          // Check if build was cancelled
          const currentBuild = await prisma.build.findUnique({ where: { id: buildId } });
          if (!currentBuild || ['CANCELLED', 'FAILED'].includes(currentBuild.status)) {
            clearInterval(heartbeatInterval);
            return;
          }

          logs += step;
          await prisma.build.update({
            where: { id: buildId },
            data: { logs },
          });

          // Simulate step duration
          await new Promise(resolve => setTimeout(resolve, 2000));
        }

        clearInterval(heartbeatInterval);

        // Complete successfully
        const finishedAt = new Date();
        const duration = Math.floor((finishedAt.getTime() - (build.startedAt?.getTime() || finishedAt.getTime())) / 1000);

        await prisma.build.update({
          where: { id: buildId },
          data: {
            status: 'SUCCESS',
            finishedAt,
            duration,
            logs: logs + '\nBuild completed successfully!\n',
          },
        });

        // Decrement worker load (only if > 0 to prevent negative)
        await prisma.worker.update({
          where: { id: workerId, currentLoad: { gt: 0 } },
          data: {
            currentLoad: { decrement: 1 },
            status: 'ONLINE',
          },
        }).catch(() => {
          // If update failed (currentLoad was 0), just set status to ONLINE
          prisma.worker.update({
            where: { id: workerId },
            data: { status: 'ONLINE' },
          }).catch(() => {});
        });

        console.log(`[BuildQueue] Build #${build.number} completed successfully`);

      } catch (error) {
        console.error('[BuildQueue] Build execution error:', error);

        // Try to mark build as failed
        try {
          await prisma.build.update({
            where: { id: buildId },
            data: {
              status: 'FAILED',
              finishedAt: new Date(),
              error: error instanceof Error ? error.message : 'Unknown error',
            },
          });

          // Decrement worker load (only if > 0 to prevent negative)
          await prisma.worker.update({
            where: { id: workerId, currentLoad: { gt: 0 } },
            data: {
              currentLoad: { decrement: 1 },
              status: 'ONLINE',
            },
          }).catch(() => {
            prisma.worker.update({
              where: { id: workerId },
              data: { status: 'ONLINE' },
            }).catch(() => {});
          });
        } catch (e) {
          console.error('[BuildQueue] Failed to update build error state:', e);
        }
      }
    }, 1000); // Small delay before starting
  }

  private async requeueOrphanedBuilds() {
    // Find QUEUED builds whose worker is no longer ONLINE
    const orphanedBuilds = await prisma.build.findMany({
      where: {
        status: 'QUEUED',
        worker: {
          status: { not: 'ONLINE' },
        },
      },
    });

    for (const build of orphanedBuilds) {
      await prisma.build.update({
        where: { id: build.id },
        data: {
          status: 'PENDING',
          workerId: null,
          queuedAt: null,
        } as any,
      });
      console.log(`[BuildQueue] Requeued orphaned build #${build.number}`);
    }
  }

  private async checkStuckBuilds() {
    // Find RUNNING builds whose worker hasn't sent heartbeat in 60 seconds
    const cutoff = new Date(Date.now() - 60000);

    const stuckBuilds = await prisma.build.findMany({
      where: {
        status: 'RUNNING',
        worker: {
          lastSeen: { lt: cutoff },
        },
      },
    });

    for (const build of stuckBuilds) {
      await prisma.build.update({
        where: { id: build.id },
        data: {
          status: 'PENDING',
          workerId: null,
          error: 'Worker lost connection - build requeued',
          logs: (build.logs || '') + '\n[SYSTEM] Worker lost connection - build requeued\n',
        },
      });

      // Decrement worker load if worker still exists (only if > 0 to prevent negative)
      if (build.workerId) {
        const workerId = build.workerId;
        await prisma.worker.update({
          where: { id: workerId, currentLoad: { gt: 0 } },
          data: {
            currentLoad: { decrement: 1 },
            status: 'ONLINE',
          },
        }).catch(() => {
          prisma.worker.update({
            where: { id: workerId },
            data: { status: 'ONLINE' },
          }).catch(() => {});
        });
      }

      console.log(`[BuildQueue] Requeued stuck build #${build.number} (worker offline)`);
    }
  }
}

// Singleton instance
export const buildQueueProcessor = new BuildQueueProcessor();