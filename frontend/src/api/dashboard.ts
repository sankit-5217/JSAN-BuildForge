import { api } from './client';

export interface DashboardStats {
  projects: { total: number; active: number };
  builds: {
    total: number;
    pending: number;
    running: number;
    success: number;
    failed: number;
    successRate: number;
    avgQueueTime: number;
    avgBuildDuration: number;
  };
  workers: { total: number; online: number };
  artifacts: { total: number; totalSize: number };
}

export interface ProjectDashboardStats {
  builds: {
    total: number;
    pending: number;
    running: number;
    success: number;
    failed: number;
    successRate: number;
    avgQueueTime: number;
    avgBuildDuration: number;
  };
  artifacts: { total: number; totalSize: number };
  recentBuilds: any[];
  dailyTrend: Array<{
    date: string;
    total: number;
    success: number;
    failed: number;
  }>;
}

export interface WorkerUtilization {
  id: string;
  name: string;
  status: string;
  capabilities: string[];
  maxParallel: number;
  currentLoad: number;
  totalBuilds: number;
  recentBuilds: number;
  completedBuilds: number;
  avgDuration: number;
  lastWeekBuilds: number;
  lastSeen: string;
}

export interface BuildTrend {
  date: string;
  total: number;
  success: number;
  failed: number;
  avgDuration: number;
}

export const dashboardApi = {
  getGlobalStats: () => api.get<DashboardStats>('/dashboard/stats'),
  getProjectStats: (projectId: string) => api.get<ProjectDashboardStats>(`/dashboard/projects/${projectId}/stats`),
  getWorkerUtilization: () => api.get<WorkerUtilization[]>('/dashboard/workers'),
  getBuildTrend: () => api.get<BuildTrend[]>('/dashboard/builds/trend'),
};