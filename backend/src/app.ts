import express, { Application, Request, Response, NextFunction } from 'express';
import cors from 'cors';
import helmet from 'helmet';
import morgan from 'morgan';
import { config } from './config';
import { prisma } from './lib/prisma';
import { buildQueueProcessor } from './services/buildQueue';
import { authenticate, authorizeProject, authorizeGlobal } from './middleware/auth';
import { AppError, isAppError } from './lib/errors';

// Routes
import healthRoutes from './routes/health';
import projectRoutes from './routes/projects';
import projectMemberRoutes from './routes/projectMembers';
import buildRoutes from './routes/builds';
import workerRoutes from './routes/workers';
import artifactRoutes from './routes/artifacts';
import releaseRoutes from './routes/releases';
import authRoutes from './routes/auth';
import dashboardRoutes from './routes/dashboard';

// Async middleware wrapper for Express 4
const asyncHandler = (fn: (req: Request, res: Response, next: NextFunction) => Promise<any>) =>
  (req: Request, res: Response, next: NextFunction) =>
    Promise.resolve(fn(req, res, next)).catch(next);

const app: Application = express();

// Start build queue processor
buildQueueProcessor.start();

// Graceful shutdown
process.on('SIGTERM', () => {
  buildQueueProcessor.stop();
  process.exit(0);
});
process.on('SIGINT', () => {
  buildQueueProcessor.stop();
  process.exit(0);
});

// Middleware
app.use(helmet({
  crossOriginResourcePolicy: { policy: 'cross-origin' },
}));
app.use(cors(config.cors));
app.use(morgan('dev'));
app.use(express.json({ limit: '10mb' }));
app.use(express.urlencoded({ extended: true }));

// Health check (no auth required)
app.use('/health', healthRoutes);

// Auth routes (handle their own authentication)
app.use('/api/auth', authRoutes);

// Protected API routes - require authentication
app.use('/api/projects', authenticate, projectRoutes);
app.use('/api/projects/:projectId/members', authenticate, asyncHandler(authorizeProject(['OWNER', 'ADMIN'])), projectMemberRoutes);
app.use('/api/builds', authenticate, buildRoutes);
app.use('/api/workers', authenticate, asyncHandler(authorizeGlobal(['ADMIN'])), workerRoutes);
app.use('/api/artifacts', authenticate, artifactRoutes);
app.use('/api/releases', authenticate, releaseRoutes);
app.use('/api/dashboard', authenticate, dashboardRoutes);

// 404 handler
app.use((req: Request, res: Response) => {
  res.status(404).json({ error: 'Not found', path: req.path });
});

// Global error handler
app.use((err: Error, req: Request, res: Response, next: NextFunction) => {
  console.error('Error:', err);
  const statusCode = isAppError(err) ? err.statusCode : 500;
  res.status(statusCode).json({
    error: isAppError(err) ? err.message : 'Internal server error',
    message: config.nodeEnv === 'development' && !isAppError(err) ? err.message : undefined,
    code: isAppError(err) ? err.code : undefined,
  });
});

export default app;