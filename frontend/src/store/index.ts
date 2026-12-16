import { create } from 'zustand';
import { persist } from 'zustand/middleware';
import { projectsApi, buildsApi, workersApi, artifactsApi, releasesApi, authApi } from '../api/client';
import type { Project, Build, Worker, Artifact, Release, UserProfile } from '../api/client';

// Project store
interface ProjectState {
  projects: Project[];
  currentProject: Project | null;
  isLoading: boolean;
  error: string | null;
  fetchProjects: () => Promise<void>;
  setCurrentProject: (project: Project | null) => void;
  addProject: (project: Project) => void;
  updateProject: (project: Project) => void;
  removeProject: (id: string) => void;
}

export const useProjectStore = create<ProjectState>()(
  persist(
    (set) => ({
      projects: [],
      currentProject: null,
      isLoading: false,
      error: null,

      fetchProjects: async () => {
        set({ isLoading: true, error: null });
        try {
          const response = await projectsApi.list();
          set({ projects: response.data, isLoading: false });
        } catch {
          set({ error: 'Failed to fetch projects', isLoading: false });
        }
      },

      setCurrentProject: (project) => set({ currentProject: project }),

      addProject: (project) => set((state) => ({ projects: [project, ...state.projects] })),

      updateProject: (project) => set((state) => ({
        projects: state.projects.map((p) => (p.id === project.id ? project : p)),
        currentProject: state.currentProject?.id === project.id ? project : state.currentProject,
      })),

      removeProject: (id) => set((state) => ({
        projects: state.projects.filter((p) => p.id !== id),
        currentProject: state.currentProject?.id === id ? null : state.currentProject,
      })),
    }),
    { name: 'project-store', partialize: (state) => ({ currentProject: state.currentProject }) }
  )
);

// Build store
interface BuildState {
  builds: Build[];
  currentBuild: Build | null;
  isLoading: boolean;
  error: string | null;
  fetchBuilds: (params?: { projectId?: string; status?: string }) => Promise<void>;
  setCurrentBuild: (build: Build | null) => void;
  addBuild: (build: Build) => void;
  updateBuild: (build: Build) => void;
}

export const useBuildStore = create<BuildState>((set) => ({
  builds: [],
  currentBuild: null,
  isLoading: false,
  error: null,

  fetchBuilds: async (params) => {
    set({ isLoading: true, error: null });
    try {
      const response = await buildsApi.list(params);
      set({ builds: response.data.builds, isLoading: false });
    } catch (error) {
      set({ error: 'Failed to fetch builds', isLoading: false });
    }
  },

  setCurrentBuild: (build) => set({ currentBuild: build }),

  addBuild: (build) => set((state) => ({ builds: [build, ...state.builds] })),

  updateBuild: (build) => set((state) => ({
    builds: state.builds.map((b) => (b.id === build.id ? build : b)),
    currentBuild: state.currentBuild?.id === build.id ? build : state.currentBuild,
  })),
}));

// Worker store
interface WorkerState {
  workers: Worker[];
  isLoading: boolean;
  error: string | null;
  fetchWorkers: () => Promise<void>;
  addWorker: (worker: Worker) => void;
  updateWorker: (worker: Worker) => void;
  removeWorker: (id: string) => void;
}

export const useWorkerStore = create<WorkerState>((set) => ({
  workers: [],
  isLoading: false,
  error: null,

  fetchWorkers: async () => {
    set({ isLoading: true, error: null });
    try {
      const response = await workersApi.list();
      set({ workers: response.data, isLoading: false });
    } catch (error) {
      set({ error: 'Failed to fetch workers', isLoading: false });
    }
  },

  addWorker: (worker) => set((state) => ({ workers: [worker, ...state.workers] })),

  updateWorker: (worker) => set((state) => ({
    workers: state.workers.map((w) => (w.id === worker.id ? worker : w)),
  })),

  removeWorker: (id) => set((state) => ({
    workers: state.workers.filter((w) => w.id !== id),
  })),
}));

// Artifact store
interface ArtifactState {
  artifacts: Artifact[];
  isLoading: boolean;
  error: string | null;
  fetchArtifacts: (params?: { projectId?: string; buildId?: string; type?: string; limit?: number; offset?: number }) => Promise<void>;
  addArtifact: (artifact: Artifact) => void;
  removeArtifact: (id: string) => void;
}

export const useArtifactStore = create<ArtifactState>((set) => ({
  artifacts: [],
  isLoading: false,
  error: null,

  fetchArtifacts: async (params) => {
    set({ isLoading: true, error: null });
    try {
      const response = await artifactsApi.list(params);
      set({ artifacts: response.data.artifacts, isLoading: false });
    } catch (error) {
      set({ error: 'Failed to fetch artifacts', isLoading: false });
    }
  },

  addArtifact: (artifact) => set((state) => ({ artifacts: [artifact, ...state.artifacts] })),

  removeArtifact: (id) => set((state) => ({
    artifacts: state.artifacts.filter((a) => a.id !== id),
  })),
}));

// Releases store
interface ReleaseState {
  releases: Release[];
  isLoading: boolean;
  error: string | null;
  fetchReleases: (params?: { projectId?: string; status?: string }) => Promise<void>;
  createRelease: (data: any) => Promise<void>;
  deleteRelease: (id: string) => Promise<void>;
  publishRelease: (id: string) => Promise<void>;
  archiveRelease: (id: string) => Promise<void>;
}

export const useReleasesStore = create<ReleaseState>((set) => ({
  releases: [],
  isLoading: false,
  error: null,

  fetchReleases: async (params) => {
    set({ isLoading: true, error: null });
    try {
      const response = await releasesApi.list(params);
      set({ releases: response.data.releases, isLoading: false });
    } catch (error) {
      set({ error: 'Failed to fetch releases', isLoading: false });
    }
  },

  createRelease: async (data) => {
    set({ isLoading: true, error: null });
    try {
      const response = await releasesApi.create(data);
      set((state) => ({ releases: [response.data, ...state.releases], isLoading: false }));
    } catch (error) {
      set({ error: 'Failed to create release', isLoading: false });
      throw error;
    }
  },

  deleteRelease: async (id) => {
    set({ isLoading: true, error: null });
    try {
      await releasesApi.delete(id);
      set((state) => ({ releases: state.releases.filter((r) => r.id !== id), isLoading: false }));
    } catch (error) {
      set({ error: 'Failed to delete release', isLoading: false });
      throw error;
    }
  },

  publishRelease: async (id) => {
    set({ isLoading: true, error: null });
    try {
      const response = await releasesApi.publish(id);
      set((state) => ({
        releases: state.releases.map((r) => (r.id === id ? response.data : r)),
        isLoading: false,
      }));
    } catch (error) {
      set({ error: 'Failed to publish release', isLoading: false });
      throw error;
    }
  },

  archiveRelease: async (id) => {
    set({ isLoading: true, error: null });
    try {
      const response = await releasesApi.archive(id);
      set((state) => ({
        releases: state.releases.map((r) => (r.id === id ? response.data : r)),
        isLoading: false,
      }));
    } catch (error) {
      set({ error: 'Failed to archive release', isLoading: false });
      throw error;
    }
  },
}));

// UI store
interface UIState {
  sidebarOpen: boolean;
  toggleSidebar: () => void;
  setSidebarOpen: (open: boolean) => void;
  isLoading: boolean;
  setLoading: (loading: boolean) => void;
  error: string | null;
  setError: (error: string | null) => void;
  clearError: () => void;
}

export const useUIStore = create<UIState>()(
  persist(
    (set) => ({
      sidebarOpen: true,
      toggleSidebar: () => set((state) => ({ sidebarOpen: !state.sidebarOpen })),
      setSidebarOpen: (open) => set({ sidebarOpen: open }),
      isLoading: false,
      setLoading: (loading) => set({ isLoading: loading }),
      error: null,
      setError: (error) => set({ error }),
      clearError: () => set({ error: null }),
    }),
    { name: 'ui-store' }
  )
);

// Auth store
interface AuthState {
  user: UserProfile | null;
  token: string | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  error: string | null;
  login: (accessToken: string) => Promise<void>;
  logout: () => void;
  refresh: () => Promise<void>;
  updateProfile: (data: Partial<UserProfile>) => Promise<void>;
  setToken: (token: string | null) => void;
  initializeAuth: () => Promise<void>;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set, get) => ({
      user: null,
      token: null,
      isAuthenticated: false,
      isLoading: false,
      error: null,

      login: async (accessToken: string) => {
        set({ isLoading: true, error: null });
        try {
          const response = await authApi.entraLogin(accessToken);
          const { token, user } = response.data;
          localStorage.setItem('auth_token', token);
          set({ user, token, isAuthenticated: true, isLoading: false });
        } catch (error: any) {
          set({ error: error.response?.data?.message || 'Login failed', isLoading: false });
          throw error;
        }
      },

      logout: () => {
        localStorage.removeItem('auth_token');
        set({ user: null, token: null, isAuthenticated: false });
      },

      refresh: async () => {
        const { token } = get();
        if (!token) return;
        try {
          const response = await authApi.refresh();
          const { token: newToken, user } = response.data;
          localStorage.setItem('auth_token', newToken);
          set({ user, token: newToken, isAuthenticated: true });
        } catch {
          get().logout();
        }
      },

      updateProfile: async (data) => {
        const { user } = get();
        if (!user) return;
        try {
          const response = await authApi.updateProfile(data);
          set({ user: response.data });
        } catch (error: any) {
          throw error;
        }
      },

      setToken: (token) => {
        if (token) {
          localStorage.setItem('auth_token', token);
        } else {
          localStorage.removeItem('auth_token');
        }
        set({ token, isAuthenticated: !!token });
      },

      initializeAuth: async () => {
        const token = localStorage.getItem('auth_token');
        if (!token) {
          set({ isAuthenticated: false, isLoading: false });
          return;
        }

        set({ token, isLoading: true });
        try {
          const response = await authApi.me();
          set({ user: response.data, isAuthenticated: true, isLoading: false });
        } catch {
          localStorage.removeItem('auth_token');
          set({ user: null, token: null, isAuthenticated: false, isLoading: false });
        }
      },
    }),
    { name: 'auth-store', partialize: (state) => ({ token: state.token, user: state.user, isAuthenticated: state.isAuthenticated }) }
  )
);