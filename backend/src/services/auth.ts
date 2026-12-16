import { config } from '../config';
import { prisma } from '../lib/prisma';
import * as jwt from 'jsonwebtoken';
import * as jose from 'jose';
import * as crypto from 'crypto';
import * as bcrypt from 'bcryptjs';

export interface TokenPayload {
  sub: string;
  email: string;
  name: string;
  roles: string[];
  projectRoles?: Record<string, string>; // projectId -> role
  iat?: number;
  exp?: number;
}

export interface EntraTokenClaims {
  sub: string;
  email: string;
  name: string;
  preferred_username: string;
  roles: string[];
  groups: string[];
  tid: string; // tenant ID
  aud: string | string[]; // client ID
  iss: string; // issuer
  exp: number;
  iat: number;
}

let entraPublicKeys: jose.RemoteJWKSet | null = null;

async function getEntraPublicKeys(): Promise<jose.RemoteJWKSet> {
  if (entraPublicKeys) return entraPublicKeys;

  const jwksUri = `https://login.microsoftonline.com/${config.entra.tenantId}/discovery/v2.0/keys`;
  entraPublicKeys = jose.createRemoteJWKSet(new URL(jwksUri));
  return entraPublicKeys;
}

export async function verifyEntraToken(token: string): Promise<EntraTokenClaims | null> {
  try {
    const keys = await getEntraPublicKeys();
    const { payload } = await jose.jwtVerify(token, keys, {
      issuer: `https://login.microsoftonline.com/${config.entra.tenantId}/v2.0`,
      audience: config.entra.clientId,
    });

    return payload as unknown as EntraTokenClaims;
  } catch (error) {
    console.error('Entra token verification failed:', error);
    return null;
  }
}

export function generateJwtToken(payload: Omit<TokenPayload, 'iat' | 'exp'>): string {
  return jwt.sign(payload, config.jwt.secret, { expiresIn: config.jwt.expiresIn as jwt.SignOptions['expiresIn'] });
}

export function verifyJwtToken(token: string): TokenPayload | null {
  try {
    return jwt.verify(token, config.jwt.secret) as TokenPayload;
  } catch (error) {
    return null;
  }
}

export async function getOrCreateUserFromEntra(claims: EntraTokenClaims): Promise<{ user: any; isNew: boolean }> {
  // Find or create user by providerId (Entra object ID)
  let user = await prisma.user.findUnique({
    where: { providerId: claims.sub },
  });

  const isNew = !user;

  if (isNew) {
    // Check if user exists with same email (migration from other provider)
    const existingByEmail = await prisma.user.findUnique({
      where: { email: claims.email },
    });

    if (existingByEmail) {
      // Link Entra ID to existing account
      user = await prisma.user.update({
        where: { id: existingByEmail.id },
        data: {
          provider: 'entra',
          providerId: claims.sub,
          name: claims.name || existingByEmail.name,
          avatarUrl: existingByEmail.avatarUrl,
        },
      });
    } else {
      // Create new user
      user = await prisma.user.create({
        data: {
          email: claims.email,
          name: claims.name || claims.preferred_username,
          provider: 'entra',
          providerId: claims.sub,
          role: 'DEVELOPER', // Default role
        },
      });
    }
  } else if (user) {
    // Update user info if changed
    user = await prisma.user.update({
      where: { id: user.id },
      data: {
        name: claims.name || user.name,
        email: claims.email,
        avatarUrl: user.avatarUrl,
      },
    });
  }

  return { user: user!, isNew };
}

export function getUserProjectRole(user: any, projectId: string): string {
  // Check global role first
  if (user.role === 'ADMIN') return 'ADMIN';

  // Check project-specific role
  const member = user.projects?.find((p: any) => p.projectId === projectId);
  if (member) return member.role;

  return 'VIEWER'; // Default fallback
}

export function hasPermission(userRole: string, requiredRoles: string[]): boolean {
  const roleHierarchy: Record<string, number> = {
    OWNER: 4,
    ADMIN: 3,
    DEVELOPER: 2,
    VIEWER: 1,
  };

  const userLevel = roleHierarchy[userRole] || 0;
  return requiredRoles.some(role => (roleHierarchy[role] || 0) <= userLevel);
}

export function createAuditLog(data: {
  userId: string;
  action: string;
  entity: string;
  entityId: string;
  metadata?: Record<string, any>;
  ipAddress?: string;
  userAgent?: string;
}): Promise<void> {
  return prisma.auditLog.create({
    data: {
      userId: data.userId,
      action: data.action,
      entity: data.entity,
      entityId: data.entityId,
      metadata: data.metadata || {},
      ipAddress: data.ipAddress,
      userAgent: data.userAgent,
    },
  }).then(() => {});
}

export function hashApiKey(apiKey: string): string {
  return crypto.createHash('sha256').update(apiKey).digest('hex');
}

export async function hashPassword(password: string): Promise<string> {
  const saltRounds = 12;
  return bcrypt.hash(password, saltRounds);
}

export async function verifyPassword(password: string, hash: string): Promise<boolean> {
  return bcrypt.compare(password, hash);
}

export function hasProjectRole(userRole: string, requiredRoles: string[]): boolean {
  return hasPermission(userRole, requiredRoles);
}

export function hasGlobalRole(userRole: string, requiredRoles: string[]): boolean {
  return hasPermission(userRole, requiredRoles);
}

export interface ApiKeyParts {
  key: string;
  prefix: string;
  hash: string;
}

export function generateApiKey(): ApiKeyParts {
  const key = `bf_${crypto.randomBytes(16).toString('hex')}`; // 16 bytes = 32 hex chars
  const prefix = key.substring(0, 11); // bf_ + 8 chars = 11 total
  const hash = hashApiKey(key);
  return { key, prefix, hash };
}