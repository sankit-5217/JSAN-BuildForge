import { config } from '../config';
import * as crypto from 'crypto';
import * as fs from 'fs';
import * as path from 'path';

// Use process.cwd() for base directory (works in both CJS and ESM)
const BASE_DIR = process.cwd();

export interface StorageProvider {
  upload(filePath: string, content: Buffer, contentType: string): Promise<string>;
  download(filePath: string): Promise<Buffer>;
  delete(filePath: string): Promise<void>;
  getSignedUrl(filePath: string, expiresIn: number): Promise<string>;
  fileExists(filePath: string): Promise<boolean>;
}

class LocalStorageProvider implements StorageProvider {
  private basePath: string;

  constructor() {
    this.basePath = path.resolve(BASE_DIR, config.storage.localPath);
    this.ensureDir(this.basePath);
  }

  private ensureDir(dir: string): void {
    if (!fs.existsSync(dir)) {
      fs.mkdirSync(dir, { recursive: true });
    }
  }

  private getFullPath(filePath: string): string {
    return path.join(this.basePath, filePath);
  }

  async upload(filePath: string, content: Buffer, contentType: string): Promise<string> {
    const fullPath = this.getFullPath(filePath);
    this.ensureDir(path.dirname(fullPath));
    await fs.promises.writeFile(fullPath, content);
    return filePath;
  }

  async download(filePath: string): Promise<Buffer> {
    const fullPath = this.getFullPath(filePath);
    if (!fs.existsSync(fullPath)) {
      throw new Error('File not found');
    }
    return fs.promises.readFile(fullPath);
  }

  async delete(filePath: string): Promise<void> {
    const fullPath = this.getFullPath(filePath);
    if (fs.existsSync(fullPath)) {
      await fs.promises.unlink(fullPath);
    }
  }

  async getSignedUrl(filePath: string, expiresIn: number): Promise<string> {
    // For local storage, return a direct download URL with a token
    // In production, this would be a proper signed URL
    const token = crypto.randomBytes(16).toString('hex');
    const expiry = Date.now() + expiresIn * 1000;
    // Store token with expiry in memory (in production use Redis)
    signedUrlCache.set(`${token}:${filePath}`, expiry);
    return `/api/artifacts/download/${filePath}?token=${token}&expires=${expiry}`;
  }

  async fileExists(filePath: string): Promise<boolean> {
    const fullPath = this.getFullPath(filePath);
    return fs.existsSync(fullPath);
  }
}

// In-memory cache for signed URL tokens (use Redis in production)
const signedUrlCache = new Map<string, number>();

export function verifySignedUrl(token: string, filePath: string): boolean {
  const key = `${token}:${filePath}`;
  const expiry = signedUrlCache.get(key);
  if (!expiry) return false;
  if (Date.now() > expiry) {
    signedUrlCache.delete(key);
    return false;
  }
  return true;
}

class S3StorageProvider implements StorageProvider {
  // S3 implementation would go here
  // For now, throw not implemented
  async upload(): Promise<string> { throw new Error('S3 not implemented'); }
  async download(): Promise<Buffer> { throw new Error('S3 not implemented'); }
  async delete(): Promise<void> { throw new Error('S3 not implemented'); }
  async getSignedUrl(): Promise<string> { throw new Error('S3 not implemented'); }
  async fileExists(): Promise<boolean> { throw new Error('S3 not implemented'); }
}

let provider: StorageProvider;

export function getStorageProvider(): StorageProvider {
  if (!provider) {
    switch (config.storage.provider) {
      case 's3':
        provider = new S3StorageProvider();
        break;
      case 'local':
      default:
        provider = new LocalStorageProvider();
        break;
    }
  }
  return provider;
}

export function generateFilePath(projectId: string, buildId: string, fileName: string): string {
  const timestamp = Date.now();
  const hash = crypto.createHash('md5').update(`${projectId}-${buildId}-${fileName}-${timestamp}`).digest('hex').slice(0, 8);
  const ext = path.extname(fileName);
  return `projects/${projectId}/builds/${buildId}/${hash}${ext}`;
}

export function calculateChecksum(content: Buffer): string {
  return crypto.createHash('sha256').update(content).digest('hex');
}