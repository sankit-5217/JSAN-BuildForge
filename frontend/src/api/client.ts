import axios, { AxiosError, InternalAxiosRequestConfig } from 'axios';

const API_BASE = import.meta.env.VITE_API_BASE || '/api';

export const api = axios.create({
  baseURL: API_BASE,
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 30000,
});

// Request interceptor for auth (Week 6)
api.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const token = localStorage.getItem('auth_token');
  if (token && config.headers) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Response interceptor for error handling
api.interceptors.response.use(
  (response) => response,
  (error: AxiosError) => {
    if (error.response?.status === 401) {
      localStorage.removeItem('auth_token');
      window.location.href = '/login';
    }
    return Promise.reject(error);
  }
);

// API functions
export const projectsApi = {
  list: () => api.get<Project[]>('/projects'),
  get: (id: string) => api.get<Project>(`/projects/${id}`),
  create: (data: CreateProjectInput) => api.post<Project>('/projects', data),
  update: (id: string, data: Partial<CreateProjectInput>) => api.patch<Project>(`/projects/${id}`, data),
  delete: (id: string) => api.delete(`/projects/${id}`),
};

export const buildsApi = {
  list: (params?: BuildListParams) => api.get<BuildListResponse>('/builds', { params }),
  get: (id: string) => api.get<Build>(`/builds/${id}`),
  create: (data: CreateBuildInput) => api.post<Build>('/builds', data),
  update: (id: string, data: Partial<Build>) => api.patch<Build>(`/builds/${id}`, data),
  cancel: (id: string) => api.post<Build>(`/builds/${id}/cancel`),
};

export const workersApi = {
  list: () => api.get<Worker[]>('/workers'),
  get: (id: string) => api.get<Worker>(`/workers/${id}`),
  create: (data: CreateWorkerInput) => api.post<Worker>('/workers', data),
  update: (id: string, data: Partial<CreateWorkerInput>) => api.patch<Worker>(`/workers/${id}`, data),
  delete: (id: string) => api.delete(`/workers/${id}`),
  heartbeat: (id: string, data: { status?: string; currentLoad?: number }) => api.post<Worker>(`/workers/${id}/heartbeat`, data),
};

export const artifactsApi = {
  list: (params?: ArtifactListParams) => api.get<ArtifactListResponse>('/artifacts', { params }),
  get: (id: string) => api.get<Artifact>(`/artifacts/${id}`),
  create: (data: CreateArtifactInput) => api.post<Artifact>('/artifacts', data),
  upload: (data: FormData) => api.post<Artifact>('/artifacts/upload', data, {
    headers: { 'Content-Type': 'multipart/form-data' },
  }),
  getDownloadUrl: (id: string, expiresIn?: number) => api.get<{ downloadUrl: string; expiresIn: number }>(`/artifacts/${id}/download-url`, { params: { expiresIn } }),
  delete: (id: string) => api.delete(`/artifacts/${id}`),
};

export const releasesApi = {
  list: (params?: ReleaseListParams) => api.get<ReleaseListResponse>('/releases', { params }),
  get: (id: string) => api.get<Release>(`/releases/${id}`),
  create: (data: CreateReleaseInput) => api.post<Release>('/releases', data),
  update: (id: string, data: UpdateReleaseInput) => api.put<Release>(`/releases/${id}`, data),
  publish: (id: string) => api.post<Release>(`/releases/${id}/publish`),
  archive: (id: string) => api.post<Release>(`/releases/${id}/archive`),
  delete: (id: string) => api.delete(`/releases/${id}`),
};

export const projectMembersApi = {
  list: (projectId: string) => api.get<ProjectMember[]>(`/projects/${projectId}/members`),
  add: (projectId: string, data: AddMemberInput) => api.post<ProjectMember>(`/projects/${projectId}/members`, data),
  update: (projectId: string, memberId: string, data: UpdateMemberInput) => api.patch<ProjectMember>(`/projects/${projectId}/members/${memberId}`, data),
  remove: (projectId: string, memberId: string) => api.delete(`/projects/${projectId}/members/${memberId}`),
};

export const healthApi = {
  check: () => api.get<{ status: string; database: string }>('/health'),
  ready: () => api.get<{ ready: boolean }>('/health/ready'),
};

export const authApi = {
  entraLogin: (accessToken: string) => api.post<AuthResponse>('/auth/entra', { accessToken }),
  refresh: () => api.post<AuthResponse>('/auth/refresh'),
  me: () => api.get<UserProfile>('/auth/me'),
  updateProfile: (data: Partial<UserProfile>) => api.put<UserProfile>('/auth/me', data),
  listUsers: (params?: { limit?: number; offset?: number; search?: string }) => api.get<UserListResponse>('/auth/users', { params }),
  updateUserRole: (id: string, role: string) => api.put<{ id: string; email: string; name: string | null; role: string }>(`/auth/users/${id}/role`, { role }),
  deleteUser: (id: string) => api.delete(`/auth/users/${id}`),
  createApiKey: (name: string) => api.post<ApiKeyCreateResponse>('/auth/api-keys', { name }),
  listApiKeys: () => api.get<{ keys: ApiKey[] }>('/auth/api-keys'),
  deleteApiKey: (id: string) => api.delete(`/auth/api-keys/${id}`),
};

// Types (matching backend Prisma models)
export interface User {
  id: string;
  email: string;
  name: string | null;
  avatarUrl: string | null;
  provider: string;
  providerId: string;
  role: 'ADMIN' | 'DEVELOPER' | 'VIEWER';
  createdAt: string;
  updatedAt: string;
}

export interface Project {
  id: string;
  name: string;
  slug: string;
  description: string | null;
  repository: string | null;
  branch: string;
  isActive: boolean;
  createdAt: string;
  updatedAt: string;
  _count?: {
    builds: number;
    members: number;
    artifacts: number;
  };
  members?: ProjectMember[];
}

export interface ProjectMember {
  id: string;
  userId: string;
  projectId: string;
  role: 'OWNER' | 'ADMIN' | 'DEVELOPER' | 'VIEWER';
  joinedAt: string;
  user: Pick<User, 'id' | 'name' | 'email' | 'avatarUrl' | 'provider'>;
}

export interface Build {
  id: string;
  projectId: string;
  number: number;
  status: 'PENDING' | 'QUEUED' | 'RUNNING' | 'SUCCESS' | 'FAILED' | 'CANCELLED';
  trigger: 'MANUAL' | 'PUSH' | 'PR' | 'SCHEDULED' | 'API';
  branch: string;
  commitSha: string;
  commitMsg: string | null;
  triggeredById: string;
  startedAt: string | null;
  finishedAt: string | null;
  duration: number | null;
  error: string | null;
  logs: string | null;
  createdAt: string;
  updatedAt: string;
  project?: Pick<Project, 'id' | 'name' | 'slug'>;
  triggeredBy?: Pick<User, 'id' | 'name' | 'email'>;
  worker?: Pick<Worker, 'id' | 'name' | 'status' | 'currentLoad' | 'maxParallel'>;
  artifacts?: Artifact[];
  _count?: { artifacts: number };
}

export interface Worker {
  id: string;
  name: string;
  status: 'ONLINE' | 'OFFLINE' | 'BUSY' | 'MAINTENANCE';
  lastSeen: string | null;
  capabilities: string[];
  maxParallel: number;
  currentLoad: number;
  createdAt: string;
  updatedAt: string;
  builds?: Build[];
  _count?: { builds: number };
}

export interface Artifact {
  id: string;
  projectId: string;
  buildId: string;
  name: string;
  type: 'APK' | 'AAB' | 'IPA' | 'ZIP' | 'TAR_GZ' | 'OTHER';
  filePath: string;
  fileSize: number;
  checksum: string;
  uploadedById: string;
  createdAt: string;
  project?: Pick<Project, 'id' | 'name' | 'slug'>;
  build?: Pick<Build, 'id' | 'number' | 'status' | 'projectId'>;
  uploadedBy?: Pick<User, 'id' | 'name' | 'email'>;
}

export interface BuildListResponse {
  builds: Build[];
  total: number;
  limit: number;
  offset: number;
}

export interface ArtifactListResponse {
  artifacts: Artifact[];
  total: number;
  limit: number;
  offset: number;
}

// Input types
export interface CreateProjectInput {
  name: string;
  slug: string;
  description?: string;
  repository?: string;
  branch?: string;
}

export interface CreateBuildInput {
  projectId: string;
  branch?: string;
  commitSha: string;
  commitMsg?: string;
  trigger?: 'MANUAL' | 'PUSH' | 'PR' | 'SCHEDULED' | 'API';
  triggeredById: string;
}

export interface CreateWorkerInput {
  name: string;
  capabilities?: string[];
  maxParallel?: number;
}

export interface CreateArtifactInput {
  projectId: string;
  buildId: string;
  name: string;
  type: 'APK' | 'AAB' | 'IPA' | 'ZIP' | 'TAR_GZ' | 'OTHER';
  filePath: string;
  fileSize: number;
  checksum: string;
  uploadedById: string;
}

export interface BuildListParams {
  projectId?: string;
  status?: string;
  limit?: number;
  offset?: number;
}

export interface ArtifactListParams {
  projectId?: string;
  buildId?: string;
  type?: string;
  limit?: number;
  offset?: number;
}

export interface AddMemberInput {
  userId: string;
  role?: 'OWNER' | 'ADMIN' | 'DEVELOPER' | 'VIEWER';
}

export interface UpdateMemberInput {
  role: 'OWNER' | 'ADMIN' | 'DEVELOPER' | 'VIEWER';
}

// Release types
export interface Release {
  id: string;
  projectId: string;
  version: string;
  title: string | null;
  changelog: string | null;
  status: 'DRAFT' | 'PUBLISHED' | 'ARCHIVED';
  publishedAt: string | null;
  createdById: string;
  createdAt: string;
  updatedAt: string;
  project?: Pick<Project, 'id' | 'name' | 'slug'>;
  createdBy?: Pick<User, 'id' | 'name' | 'email'>;
  artifacts?: ReleaseArtifact[];
}

export interface ReleaseArtifact {
  id: string;
  releaseId: string;
  artifactId: string;
  createdAt: string;
  artifact: Artifact;
}

export interface ReleaseListResponse {
  releases: Release[];
  total: number;
  limit: number;
  offset: number;
}

export interface ReleaseListParams {
  projectId?: string;
  status?: string;
  limit?: number;
  offset?: number;
}

export interface CreateReleaseInput {
  projectId: string;
  version: string;
  title?: string;
  changelog?: string;
  artifactIds?: string[];
  status?: 'DRAFT' | 'PUBLISHED' | 'ARCHIVED';
  createdById: string;
}

export interface UpdateReleaseInput {
  version?: string;
  title?: string;
  changelog?: string;
  artifactIds?: string[];
  status?: 'DRAFT' | 'PUBLISHED' | 'ARCHIVED';
}

// Auth types
export interface AuthResponse {
  token: string;
  user: UserProfile;
  isNew?: boolean;
}

export interface UserProfile {
  id: string;
  email: string;
  name: string | null;
  avatarUrl: string | null;
  role: 'ADMIN' | 'DEVELOPER' | 'VIEWER';
  projectRoles: Record<string, 'OWNER' | 'ADMIN' | 'DEVELOPER' | 'VIEWER'>;
  createdAt?: string;
  updatedAt?: string;
}

export interface UserListResponse {
  users: UserListItem[];
  total: number;
  limit: number;
  offset: number;
}

export interface UserListItem {
  id: string;
  email: string;
  name: string | null;
  avatarUrl: string | null;
  role: 'ADMIN' | 'DEVELOPER' | 'VIEWER';
  provider: string;
  createdAt: string;
  updatedAt: string;
  _count: { projects: number; builds: number };
}

export interface ApiKey {
  id: string;
  name: string;
  prefix: string;
  lastUsedAt: string | null;
  createdAt: string;
  expiresAt: string | null;
}

export interface ApiKeyCreateResponse extends ApiKey {
  key: string;
}