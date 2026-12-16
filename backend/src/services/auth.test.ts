import { describe, it, expect } from 'vitest';
import { hashPassword, verifyPassword, generateApiKey, hasProjectRole, hasGlobalRole } from './auth';

describe('Auth Service', () => {
  describe('hashPassword', () => {
    it('should hash a password', async () => {
      const password = 'testPassword123';
      const hash = await hashPassword(password);

      expect(hash).toBeDefined();
      expect(hash).not.toBe(password);
      expect(hash.length).toBeGreaterThan(50);
    });

    it('should produce different hashes for same password', async () => {
      const password = 'testPassword123';
      const hash1 = await hashPassword(password);
      const hash2 = await hashPassword(password);

      expect(hash1).not.toBe(hash2);
    });
  });

  describe('verifyPassword', () => {
    it('should verify correct password', async () => {
      const password = 'testPassword123';
      const hash = await hashPassword(password);
      const result = await verifyPassword(password, hash);

      expect(result).toBe(true);
    });

    it('should reject incorrect password', async () => {
      const password = 'testPassword123';
      const hash = await hashPassword(password);
      const result = await verifyPassword('wrongPassword', hash);

      expect(result).toBe(false);
    });
  });

  describe('generateApiKey', () => {
    it('should generate a valid API key with prefix', () => {
      const { key, prefix, hash } = generateApiKey();

      expect(key).toMatch(/^bf_[a-zA-Z0-9]{32}$/);
      expect(prefix).toMatch(/^bf_[a-zA-Z0-9]{8}$/);
      expect(hash).toBeDefined();
      expect(hash.length).toBeGreaterThan(50);
    });

    it('should generate unique keys', () => {
      const key1 = generateApiKey();
      const key2 = generateApiKey();

      expect(key1.key).not.toBe(key2.key);
      expect(key1.prefix).not.toBe(key2.prefix);
    });
  });

  describe('hasProjectRole', () => {
    it('should return true for exact role match', () => {
      expect(hasProjectRole('OWNER', ['OWNER', 'ADMIN'])).toBe(true);
      expect(hasProjectRole('DEVELOPER', ['DEVELOPER', 'VIEWER'])).toBe(true);
    });

    it('should return true for higher role', () => {
      expect(hasProjectRole('OWNER', ['ADMIN', 'DEVELOPER'])).toBe(true);
      expect(hasProjectRole('ADMIN', ['DEVELOPER', 'VIEWER'])).toBe(true);
    });

    it('should return false for lower role', () => {
      expect(hasProjectRole('DEVELOPER', ['OWNER', 'ADMIN'])).toBe(false);
      expect(hasProjectRole('VIEWER', ['ADMIN', 'DEVELOPER'])).toBe(false);
    });

    it('should return false for empty allowed roles', () => {
      expect(hasProjectRole('OWNER', [])).toBe(false);
    });
  });

  describe('hasGlobalRole', () => {
    it('should return true for exact role match', () => {
      expect(hasGlobalRole('ADMIN', ['ADMIN', 'DEVELOPER'])).toBe(true);
      expect(hasGlobalRole('DEVELOPER', ['DEVELOPER', 'VIEWER'])).toBe(true);
    });

    it('should return true for higher role', () => {
      expect(hasGlobalRole('ADMIN', ['DEVELOPER', 'VIEWER'])).toBe(true);
    });

    it('should return false for lower role', () => {
      expect(hasGlobalRole('DEVELOPER', ['ADMIN'])).toBe(false);
      expect(hasGlobalRole('VIEWER', ['ADMIN', 'DEVELOPER'])).toBe(false);
    });
  });
});