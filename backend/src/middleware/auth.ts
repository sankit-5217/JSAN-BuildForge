import { Request, Response, NextFunction } from 'express';
import { prisma } from '../lib/prisma';
import { verifyJwtToken, TokenPayload, getUserProjectRole, hasPermission, createAuditLog } from '../services/auth';
import { createError } from '../lib/errors';

// Extend Express Request type
declare global {
  namespace Express {
    interface Request {
      user?: TokenPayload & { id: string };
      userProjectRole?: string;
    }
  }
}

// Authentication middleware - validates JWT token
export function authenticate(req: Request, res: Response, next: NextFunction): void {
  const authHeader = req.headers.authorization;

  if (!authHeader || !authHeader.startsWith('Bearer ')) {
    throw createError('Authentication required', 401);
  }

  const token = authHeader.slice(7);
  const payload = verifyJwtToken(token);

  if (!payload) {
    throw createError('Invalid or expired token', 401);
  }

  req.user = { ...payload, id: payload.sub };
  next();
}

// Optional authentication - doesn't throw if no token
export function optionalAuth(req: Request, res: Response, next: NextFunction): void {
  const authHeader = req.headers.authorization;

  if (!authHeader || !authHeader.startsWith('Bearer ')) {
    return next();
  }

  const token = authHeader.slice(7);
  const payload = verifyJwtToken(token);

  if (payload) {
    req.user = { ...payload, id: payload.sub };
  }

  next();
}

// Authorization middleware - checks project role
export function authorizeProject(requiredRoles: string[]) {
  return async (req: Request, res: Response, next: NextFunction): Promise<void> => {
    if (!req.user) {
      throw createError('Authentication required', 401);
    }

    // Get projectId from params or body
    const projectId = req.params.projectId || req.body.projectId || req.query.projectId as string;

    if (!projectId) {
      throw createError('Project ID required', 400);
    }

    // Fetch user with project memberships
    const user = await prisma.user.findUnique({
      where: { id: req.user.id },
      include: { projects: true },
    });

    if (!user) {
      throw createError('User not found', 404);
    }

    const userRole = getUserProjectRole(user, projectId);
    req.userProjectRole = userRole;

    if (!hasPermission(userRole, requiredRoles)) {
      // Log unauthorized access attempt
      await createAuditLog({
        userId: req.user.id,
        action: 'UNAUTHORIZED_ACCESS',
        entity: 'PROJECT',
        entityId: projectId,
        metadata: { requiredRoles, userRole },
        ipAddress: req.ip,
        userAgent: req.get('user-agent'),
      });

      throw createError('Insufficient permissions', 403);
    }

    next();
  };
}

// Global role authorization (for admin-only endpoints)
export function authorizeGlobal(requiredRoles: string[]) {
  return async (req: Request, res: Response, next: NextFunction): Promise<void> => {
    if (!req.user) {
      throw createError('Authentication required', 401);
    }

    const user = await prisma.user.findUnique({
      where: { id: req.user.id },
    });

    if (!user) {
      throw createError('User not found', 404);
    }

    if (!hasPermission(user.role, requiredRoles)) {
      await createAuditLog({
        userId: req.user.id,
        action: 'UNAUTHORIZED_ACCESS',
        entity: 'GLOBAL',
        entityId: 'global',
        metadata: { requiredRoles, userRole: user.role },
        ipAddress: req.ip,
        userAgent: req.get('user-agent'),
      });

      throw createError('Insufficient permissions', 403);
    }

    next();
  };
}

// Resource ownership check
export function authorizeOwnership(getResourceUserId: (req: Request) => Promise<string | null>) {
  return async (req: Request, res: Response, next: NextFunction): Promise<void> => {
    if (!req.user) {
      throw createError('Authentication required', 401);
    }

    const resourceUserId = await getResourceUserId(req);

    if (!resourceUserId) {
      throw createError('Resource not found', 404);
    }

    // Allow if user owns the resource or is admin
    const user = await prisma.user.findUnique({ where: { id: req.user.id } });
    if (resourceUserId !== req.user.id && user?.role !== 'ADMIN') {
      throw createError('Access denied', 403);
    }

    next();
  };
}

// Audit logging middleware
export function auditLog(action: string, entity: string, getEntityId: (req: Request) => string) {
  return async (req: Request, res: Response, next: NextFunction): Promise<void> => {
    const originalSend = res.send;
    let responseBody: any;

    res.send = function (body: any): Response {
      responseBody = body;
      return originalSend.call(this, body);
    };

    res.on('finish', async () => {
      if (req.user && res.statusCode < 400) {
        try {
          await createAuditLog({
            userId: req.user.id,
            action,
            entity,
            entityId: getEntityId(req),
            metadata: {
              method: req.method,
              path: req.path,
              statusCode: res.statusCode,
              query: req.query,
              body: sanitizeBody(req.body),
            },
            ipAddress: req.ip,
            userAgent: req.get('user-agent'),
          });
        } catch (error) {
          console.error('Audit log failed:', error);
        }
      }
    });

    next();
  };
}

function sanitizeBody(body: any): any {
  if (!body) return {};
  const sanitized = { ...body };
  // Remove sensitive fields
  delete sanitized.password;
  delete sanitized.token;
  delete sanitized.secret;
  delete sanitized.apiKey;
  return sanitized;
}