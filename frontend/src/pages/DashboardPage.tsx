import { useEffect, useState } from 'react';
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  BarElement,
  ArcElement,
  Title,
  Tooltip,
  Legend,
  Filler,
} from 'chart.js';
import { Line, Bar, Doughnut } from 'react-chartjs-2';
import { dashboardApi, DashboardStats, ProjectDashboardStats, WorkerUtilization, BuildTrend } from '../api/dashboard';
import { useAuthStore } from '../store';
import { formatFileSize, formatDuration } from '../utils/format';

ChartJS.register(
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  BarElement,
  ArcElement,
  Title,
  Tooltip,
  Legend,
  Filler
);

const chartOptions = {
  responsive: true,
  maintainAspectRatio: false,
  plugins: {
    legend: {
      position: 'top' as const,
      labels: { usePointStyle: true, padding: 16 },
    },
    tooltip: {
      backgroundColor: '#1f2937',
      padding: 12,
      titleFont: { size: 14 },
      bodyFont: { size: 13 },
    },
  },
};

const lineChartOptions = {
  ...chartOptions,
  scales: {
    x: { grid: { display: false } },
    y: { beginAtZero: true, grid: { color: '#e5e7eb' } },
  },
};

const doughnutOptions = {
  ...chartOptions,
  cutout: '70%',
};

const COLORS = {
  primary: '#3b82f6',
  success: '#10b981',
  warning: '#f59e0b',
  danger: '#ef4444',
  info: '#06b6d4',
  gray: '#9ca3af',
};

export default function DashboardPage() {
  const { user } = useAuthStore();
  const isAdmin = user?.role === 'ADMIN';
  const [globalStats, setGlobalStats] = useState<DashboardStats | null>(null);
  const [projectStats, setProjectStats] = useState<ProjectDashboardStats | null>(null);
  const [workers, setWorkers] = useState<WorkerUtilization[]>([]);
  const [buildTrend, setBuildTrend] = useState<BuildTrend[]>([]);
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState<'overview' | 'projects' | 'workers' | 'trends'>('overview');

  useEffect(() => {
    loadData();
  }, []);

  const loadData = async () => {
    try {
      setLoading(true);
      if (isAdmin) {
        const [stats, workersData, trendData] = await Promise.all([
          dashboardApi.getGlobalStats(),
          dashboardApi.getWorkerUtilization(),
          dashboardApi.getBuildTrend(),
        ]);
        setGlobalStats(stats.data);
        setWorkers(workersData.data);
        setBuildTrend(trendData.data);
      }
    } catch (error) {
      console.error('Failed to load dashboard data:', error);
    } finally {
      setLoading(false);
    }
  };

  const loadProjectStats = async (projectId: string) => {
    try {
      const stats = await dashboardApi.getProjectStats(projectId);
      setProjectStats(stats.data);
      setActiveTab('projects');
    } catch (error) {
      console.error('Failed to load project stats:', error);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-primary"></div>
      </div>
    );
  }

  // Build trend chart data
  const trendChartData = {
    labels: buildTrend.map(d => new Date(d.date).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })),
    datasets: [
      {
        label: 'Total Builds',
        data: buildTrend.map(d => d.total),
        borderColor: COLORS.primary,
        backgroundColor: 'rgba(59, 130, 246, 0.1)',
        fill: true,
        tension: 0.3,
      },
      {
        label: 'Successful',
        data: buildTrend.map(d => d.success),
        borderColor: COLORS.success,
        backgroundColor: 'rgba(16, 185, 129, 0.1)',
        fill: true,
        tension: 0.3,
      },
      {
        label: 'Failed',
        data: buildTrend.map(d => d.failed),
        borderColor: COLORS.danger,
        backgroundColor: 'rgba(239, 68, 68, 0.1)',
        fill: true,
        tension: 0.3,
      },
    ],
  };

  // Build status distribution
  const statusChartData = globalStats ? {
    labels: ['Successful', 'Failed', 'Pending', 'Running'],
    datasets: [{
      data: [
        globalStats.builds.success,
        globalStats.builds.failed,
        globalStats.builds.pending,
        globalStats.builds.running,
      ],
      backgroundColor: [COLORS.success, COLORS.danger, COLORS.warning, COLORS.info],
      borderWidth: 0,
    }],
  } : null;

  // Worker utilization chart
  const workerChartData = workers.length > 0 ? {
    labels: workers.map(w => w.name),
    datasets: [
      {
        label: 'Current Load',
        data: workers.map(w => w.currentLoad),
        backgroundColor: COLORS.primary,
      },
      {
        label: 'Max Parallel',
        data: workers.map(w => w.maxParallel),
        backgroundColor: COLORS.gray,
      },
    ],
  } : null;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Dashboard</h1>
          <p className="text-gray-500 mt-1">
            {isAdmin ? 'Global system overview' : `Welcome back, ${user?.name}`}
          </p>
        </div>
        {isAdmin && globalStats && (
          <div className="flex items-center gap-4">
            <span className="px-3 py-1 bg-green-100 text-green-800 rounded-full text-sm font-medium">
              {globalStats.builds.successRate}% Success Rate
            </span>
          </div>
        )}
      </div>

      {/* Global Stats Cards (Admin only) */}
      {isAdmin && globalStats && (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          <StatCard
            title="Total Projects"
            value={globalStats.projects.total}
            icon="📁"
            color="primary"
          />
          <StatCard
            title="Total Builds"
            value={globalStats.builds.total}
            subtitle={`${globalStats.builds.successRate}% success rate`}
            icon="🔨"
            color="info"
          />
          <StatCard
            title="Active Workers"
            value={`${globalStats.workers.online}/${globalStats.workers.total}`}
            subtitle={`${globalStats.workers.online} online, ${globalStats.workers.total - globalStats.workers.online} offline`}
            icon="🖥️"
            color="success"
          />
          <StatCard
            title="Artifacts"
            value={globalStats.artifacts.total}
            subtitle={formatFileSize(globalStats.artifacts.totalSize)}
            icon="📦"
            color="warning"
          />
        </div>
      )}

      {/* Tabs */}
      <div className="bg-white rounded-xl border border-gray-200 overflow-hidden">
        <div className="border-b border-gray-200">
          <nav className="flex -mb-px" aria-label="Tabs">
            {isAdmin && (
              <button
                onClick={() => setActiveTab('overview')}
                className={`px-6 py-4 border-b-2 font-medium text-sm transition-colors ${
                  activeTab === 'overview'
                    ? 'border-primary text-primary'
                    : 'border-transparent text-gray-500 hover:text-gray-700'
                }`}
              >
                Overview
              </button>
            )}
            <button
              onClick={() => setActiveTab('projects')}
              className={`px-6 py-4 border-b-2 font-medium text-sm transition-colors ${
                activeTab === 'projects'
                  ? 'border-primary text-primary'
                  : 'border-transparent text-gray-500 hover:text-gray-700'
              }`}
            >
              Projects
            </button>
            {isAdmin && (
              <button
                onClick={() => setActiveTab('workers')}
                className={`px-6 py-4 border-b-2 font-medium text-sm transition-colors ${
                  activeTab === 'workers'
                    ? 'border-primary text-primary'
                    : 'border-transparent text-gray-500 hover:text-gray-700'
                }`}
              >
                Workers
              </button>
            )}
            {isAdmin && (
              <button
                onClick={() => setActiveTab('trends')}
                className={`px-6 py-4 border-b-2 font-medium text-sm transition-colors ${
                  activeTab === 'trends'
                    ? 'border-primary text-primary'
                    : 'border-transparent text-gray-500 hover:text-gray-700'
                }`}
              >
                Trends
              </button>
            )}
          </nav>
        </div>

        <div className="p-6">
          {/* Overview Tab */}
          {activeTab === 'overview' && isAdmin && globalStats && (
            <div className="space-y-6">
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                {/* Build Status Distribution */}
                <div className="bg-gray-50 rounded-xl p-6">
                  <h3 className="text-lg font-semibold text-gray-900 mb-4">Build Status Distribution</h3>
                  <div className="h-64">
                    {statusChartData && <Doughnut data={statusChartData} options={doughnutOptions} />}
                  </div>
                </div>

                {/* Build Trend */}
                <div className="bg-gray-50 rounded-xl p-6">
                  <h3 className="text-lg font-semibold text-gray-900 mb-4">Build Trend (30 Days)</h3>
                  <div className="h-64">
                    <Line data={trendChartData} options={lineChartOptions} />
                  </div>
                </div>
              </div>

              {/* Quick Stats */}
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <QuickStat
                  label="Avg Queue Time"
                  value={formatDuration(globalStats.builds.avgQueueTime * 1000)}
                  icon="⏱️"
                />
                <QuickStat
                  label="Avg Build Duration"
                  value={formatDuration(globalStats.builds.avgBuildDuration)}
                  icon="⚡"
                />
                <QuickStat
                  label="Pending Builds"
                  value={String(globalStats.builds.pending)}
                  icon="⏳"
                />
              </div>
            </div>
          )}

          {/* Projects Tab */}
          {activeTab === 'projects' && (
            <div>
              <div className="mb-6">
                <h3 className="text-lg font-semibold text-gray-900 mb-2">Your Projects</h3>
                <p className="text-gray-500 text-sm">Click a project to view detailed analytics</p>
              </div>
              <ProjectList onProjectClick={loadProjectStats} />
            </div>
          )}

          {/* Project Detail */}
          {projectStats && (
            <div className="space-y-6">
              <div className="flex items-center justify-between">
                <h3 className="text-lg font-semibold text-gray-900">Project Analytics</h3>
                <button
                  onClick={() => setProjectStats(null)}
                  className="text-sm text-gray-500 hover:text-gray-700"
                >
                  ← Back to projects
                </button>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mb-6">
                <StatCard
                  title="Total Builds"
                  value={projectStats.builds.total}
                  icon="🔨"
                  color="primary"
                />
                <StatCard
                  title="Success Rate"
                  value={`${projectStats.builds.successRate}%`}
                  icon="✅"
                  color="success"
                />
                <StatCard
                  title="Artifacts"
                  value={projectStats.artifacts.total}
                  subtitle={formatFileSize(projectStats.artifacts.totalSize)}
                  icon="📦"
                  color="warning"
                />
                <StatCard
                  title="Avg Duration"
                  value={formatDuration(projectStats.builds.avgBuildDuration)}
                  icon="⚡"
                  color="info"
                />
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                {/* Project Build Trend */}
                <div className="bg-gray-50 rounded-xl p-6">
                  <h4 className="font-semibold text-gray-900 mb-4">Build Trend (30 Days)</h4>
                  <div className="h-64">
                    <Line
                      data={{
                        labels: projectStats.dailyTrend.map(d => new Date(d.date).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })),
                        datasets: [
                          {
                            label: 'Total',
                            data: projectStats.dailyTrend.map(d => d.total),
                            borderColor: COLORS.primary,
                            backgroundColor: 'rgba(59, 130, 246, 0.1)',
                            fill: true,
                            tension: 0.3,
                          },
                          {
                            label: 'Success',
                            data: projectStats.dailyTrend.map(d => d.success),
                            borderColor: COLORS.success,
                            backgroundColor: 'rgba(16, 185, 129, 0.1)',
                            fill: true,
                            tension: 0.3,
                          },
                          {
                            label: 'Failed',
                            data: projectStats.dailyTrend.map(d => d.failed),
                            borderColor: COLORS.danger,
                            backgroundColor: 'rgba(239, 68, 68, 0.1)',
                            fill: true,
                            tension: 0.3,
                          },
                        ],
                      }}
                      options={lineChartOptions}
                    />
                  </div>
                </div>

                {/* Recent Builds */}
                <div className="bg-gray-50 rounded-xl p-6">
                  <h4 className="font-semibold text-gray-900 mb-4">Recent Builds</h4>
                  <div className="space-y-3 max-h-64 overflow-y-auto">
                    {projectStats.recentBuilds.length === 0 ? (
                      <p className="text-gray-500 text-center py-8">No builds yet</p>
                    ) : (
                      projectStats.recentBuilds.map((build) => (
                        <div key={build.id} className="flex items-center justify-between p-3 bg-white rounded-lg border border-gray-200">
                          <div className="flex items-center gap-3">
                            <span className={`px-2 py-1 text-xs font-medium rounded ${getStatusColor(build.status)}`}>
                              {build.status}
                            </span>
                            <span className="text-sm font-medium">#{build.number}</span>
                          </div>
                          <div className="flex items-center gap-3 text-sm text-gray-500">
                            <span>{build.triggeredBy?.name || 'Unknown'}</span>
                            {build.duration && <span>{formatDuration(build.duration)}</span>}
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* Workers Tab */}
          {activeTab === 'workers' && isAdmin && (
            <div className="space-y-6">
              <div className="bg-gray-50 rounded-xl p-6">
                <h3 className="text-lg font-semibold text-gray-900 mb-4">Worker Utilization</h3>
                <div className="h-64 mb-6">
                  {workerChartData && <Bar data={workerChartData} options={lineChartOptions} />}
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="text-left text-gray-500 border-b border-gray-200">
                        <th className="pb-3 font-medium">Worker</th>
                        <th className="pb-3 font-medium">Status</th>
                        <th className="pb-3 font-medium">Capabilities</th>
                        <th className="pb-3 font-medium">Load</th>
                        <th className="pb-3 font-medium">Total Builds</th>
                        <th className="pb-3 font-medium">Avg Duration</th>
                        <th className="pb-3 font-medium">Last Week</th>
                        <th className="pb-3 font-medium">Last Seen</th>
                      </tr>
                    </thead>
                    <tbody>
                      {workers.map((worker) => (
                        <tr key={worker.id} className="border-b border-gray-100">
                          <td className="py-3 font-medium">{worker.name}</td>
                          <td className="py-3">
                            <span className={`px-2 py-1 text-xs font-medium rounded ${worker.status === 'ONLINE' ? 'bg-green-100 text-green-800' : 'bg-gray-100 text-gray-800'}`}>
                              {worker.status}
                            </span>
                          </td>
                          <td className="py-3">
                            <span className="text-gray-600">{worker.capabilities.join(', ') || '—'}</span>
                          </td>
                          <td className="py-3">
                            <div className="flex items-center gap-2">
                              <div className="flex-1 h-2 bg-gray-200 rounded overflow-hidden">
                                <div
                                  className="h-full bg-primary"
                                  style={{ width: `${(worker.currentLoad / worker.maxParallel) * 100}%` }}
                                />
                              </div>
                              <span className="text-xs text-gray-500">{worker.currentLoad}/{worker.maxParallel}</span>
                            </div>
                          </td>
                          <td className="py-3 text-gray-600">{worker.totalBuilds}</td>
                          <td className="py-3 text-gray-600">{worker.avgDuration > 0 ? formatDuration(worker.avgDuration) : '—'}</td>
                          <td className="py-3 text-gray-600">{worker.lastWeekBuilds}</td>
                          <td className="py-3 text-gray-500">{new Date(worker.lastSeen).toLocaleString()}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}

          {/* Trends Tab */}
          {activeTab === 'trends' && isAdmin && (
            <div className="space-y-6">
              <div className="bg-gray-50 rounded-xl p-6">
                <h3 className="text-lg font-semibold text-gray-900 mb-4">Build Trends (30 Days)</h3>
                <div className="h-80">
                  <Line data={trendChartData} options={lineChartOptions} />
                </div>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="text-left text-gray-500 border-b border-gray-200">
                      <th className="pb-3 font-medium">Date</th>
                      <th className="pb-3 font-medium">Total</th>
                      <th className="pb-3 font-medium">Successful</th>
                      <th className="pb-3 font-medium">Failed</th>
                      <th className="pb-3 font-medium">Avg Duration</th>
                    </tr>
                  </thead>
                  <tbody>
                    {buildTrend.slice().reverse().map((day) => (
                      <tr key={day.date} className="border-b border-gray-100">
                        <td className="py-3 font-medium">{new Date(day.date).toLocaleDateString()}</td>
                        <td className="py-3">{day.total}</td>
                        <td className="py-3 text-green-600">{day.success}</td>
                        <td className="py-3 text-red-600">{day.failed}</td>
                        <td className="py-3">{day.avgDuration > 0 ? formatDuration(day.avgDuration) : '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function StatCard({ title, value, subtitle, icon, color }: { title: string; value: string | number; subtitle?: string; icon: string; color: string }) {
  const colorClasses = {
    primary: 'bg-blue-100 text-blue-600',
    success: 'bg-green-100 text-green-600',
    warning: 'bg-yellow-100 text-yellow-600',
    danger: 'bg-red-100 text-red-600',
    info: 'bg-cyan-100 text-cyan-600',
  };

  return (
    <div className="bg-white rounded-xl border border-gray-200 p-6">
      <div className="flex items-start justify-between">
        <div>
          <p className="text-sm text-gray-500">{title}</p>
          <p className="text-3xl font-bold text-gray-900 mt-1">{value}</p>
          {subtitle && <p className="text-sm text-gray-500 mt-1">{subtitle}</p>}
        </div>
        <div className={`${colorClasses[color as keyof typeof colorClasses]} p-3 rounded-xl`}>
          <span className="text-2xl">{icon}</span>
        </div>
      </div>
    </div>
  );
}

function QuickStat({ label, value, icon }: { label: string; value: string; icon: string }) {
  return (
    <div className="bg-gray-50 rounded-xl p-4">
      <div className="flex items-center gap-3">
        <span className="text-2xl">{icon}</span>
        <div>
          <p className="text-sm text-gray-500">{label}</p>
          <p className="text-lg font-semibold text-gray-900">{value}</p>
        </div>
      </div>
    </div>
  );
}

function ProjectList({ onProjectClick }: { onProjectClick: (id: string) => void }) {
  // This would fetch user's projects - simplified for now
  return (
    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
      {[
        { id: 'cmxnckxbw0003uohqc9m8m5v3', name: 'Demo Project', slug: 'demo-project', builds: 12, successRate: 83 },
        { id: 'cmxne67sw0000141778hzhwi0', name: 'Test Project 2', slug: 'test-project-2', builds: 5, successRate: 100 },
        { id: 'cmxneit7p0000iyiikje62zjm', name: 'Test Project 3', slug: 'test-project-3', builds: 0, successRate: 0 },
      ].map((project) => (
        <div
          key={project.id}
          onClick={() => onProjectClick(project.id)}
          className="bg-white rounded-xl border border-gray-200 p-5 hover:border-primary hover:shadow-md transition-all cursor-pointer"
        >
          <div className="flex items-start justify-between">
            <div>
              <h4 className="font-semibold text-gray-900">{project.name}</h4>
              <p className="text-sm text-gray-500">{project.slug}</p>
            </div>
            <span className="px-2 py-1 text-xs font-medium bg-gray-100 text-gray-600 rounded">
              {project.builds} builds
            </span>
          </div>
          <div className="mt-4 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <div className="w-24 h-2 bg-gray-200 rounded overflow-hidden">
                <div
                  className="h-full bg-green-500"
                  style={{ width: `${project.successRate}%` }}
                />
              </div>
              <span className="text-sm font-medium text-green-600">{project.successRate}%</span>
            </div>
            <span className="text-xs text-gray-400">Click for details</span>
          </div>
        </div>
      ))}
    </div>
  );
}

function getStatusColor(status: string): string {
  switch (status) {
    case 'SUCCESS': return 'bg-green-100 text-green-800';
    case 'FAILED': return 'bg-red-100 text-red-800';
    case 'RUNNING': return 'bg-blue-100 text-blue-800';
    case 'PENDING': return 'bg-yellow-100 text-yellow-800';
    case 'CANCELLED': return 'bg-gray-100 text-gray-800';
    default: return 'bg-gray-100 text-gray-800';
  }
}