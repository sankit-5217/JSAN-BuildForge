import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Filter, RotateCcw, Hammer } from 'lucide-react';
import { useBuildStore, useProjectStore } from '../store';
import { projectsApi } from '../api/client';
import { Card, CardContent } from '../components/ui/Card';
import { Button } from '../components/ui/Button';
import { Badge } from '../components/ui/Badge';
import { formatRelativeTime, formatDuration, getStatusBadge, getStatusLabel } from '../utils/format';

export function BuildsListPage() {
  const { builds, isLoading, error, fetchBuilds } = useBuildStore();
  const { projects } = useProjectStore();
  const [projectsLoaded, setProjectsLoaded] = useState(false);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<string>('');
  const [projectFilter, setProjectFilter] = useState<string>('');

  useEffect(() => {
    fetchBuilds({ status: statusFilter || undefined, projectId: projectFilter || undefined });
  }, [fetchBuilds, statusFilter, projectFilter]);

  useEffect(() => {
    if (!projectsLoaded) {
      projectsApi.list().then(() => {
        // Projects are stored in project store automatically
        setProjectsLoaded(true);
      }).catch(() => setProjectsLoaded(true));
    }
  }, [projectsLoaded]);

  const filteredBuilds = builds.filter((build) => {
    const matchesSearch = build.commitSha.toLowerCase().includes(search.toLowerCase()) ||
      build.commitMsg?.toLowerCase().includes(search.toLowerCase()) ||
      build.project?.name.toLowerCase().includes(search.toLowerCase());
    const matchesStatus = !statusFilter || build.status === statusFilter;
    const matchesProject = !projectFilter || build.projectId === projectFilter;
    return matchesSearch && matchesStatus && matchesProject;
  });

  const statusOptions = [
    { value: '', label: 'All Status' },
    { value: 'PENDING', label: 'Pending' },
    { value: 'QUEUED', label: 'Queued' },
    { value: 'RUNNING', label: 'Running' },
    { value: 'SUCCESS', label: 'Success' },
    { value: 'FAILED', label: 'Failed' },
    { value: 'CANCELLED', label: 'Cancelled' },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">All Builds</h1>
          <p className="text-gray-500 mt-1">View and manage builds across all projects</p>
        </div>
        <Button variant="secondary" onClick={() => fetchBuilds({ status: statusFilter, projectId: projectFilter })}>
          <RotateCcw className="h-4 w-4 mr-2" />
          Refresh
        </Button>
      </div>

      <Card>
        <CardContent className="p-4 space-y-4">
          <div className="flex flex-col sm:flex-row gap-4">
            <div className="relative flex-1">
              <Filter className="absolute left-3 top-1/2 -translate-y-1/2 h-5 w-5 text-gray-400" />
              <input
                type="text"
                placeholder="Search builds (SHA, message, project)..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="w-full pl-10 pr-4 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
              />
            </div>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="w-full sm:w-48 px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
            >
              {statusOptions.map((opt) => (
                <option key={opt.value} value={opt.value}>{opt.label}</option>
              ))}
            </select>
            <select
              value={projectFilter}
              onChange={(e) => setProjectFilter(e.target.value)}
              className="w-full sm:w-48 px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
            >
              <option value="">All Projects</option>
              {projects.map((p) => (
                <option key={p.id} value={p.id}>{p.name}</option>
              ))}
            </select>
          </div>
        </CardContent>
      </Card>

      {isLoading ? (
        <Card>
          <CardContent className="py-12 text-center">
            <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-primary-600 mx-auto" />
            <p className="mt-4 text-gray-500">Loading builds...</p>
          </CardContent>
        </Card>
      ) : error ? (
        <Card className="border-red-200">
          <CardContent className="py-8 text-center">
            <p className="text-red-600">{error}</p>
            <Button variant="secondary" onClick={() => fetchBuilds()} className="mt-4">Retry</Button>
          </CardContent>
        </Card>
      ) : filteredBuilds.length === 0 ? (
        <Card>
          <CardContent className="py-12 text-center">
            <Hammer className="h-12 w-12 text-gray-300 mx-auto mb-4" />
            <h3 className="text-lg font-medium text-gray-900">No builds found</h3>
            <p className="text-gray-500 mt-1">{search || statusFilter || projectFilter ? 'Try adjusting your filters' : 'No builds have been triggered yet'}</p>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-3">
          {filteredBuilds.map((build) => (
            <Link key={build.id} to={`/builds/${build.id}`} className="block">
              <Card className="hover:shadow-md transition-shadow">
                <CardContent className="p-4">
                  <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
                    <div className="flex items-center gap-4 min-w-0">
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-sm font-medium">#{build.number}</span>
                          <Badge variant={getStatusBadge(build.status) as any}>
                            {getStatusLabel(build.status)}
                          </Badge>
                        </div>
                        <p className="text-sm text-gray-500 mt-1 font-mono">{build.commitSha.slice(0, 8)}</p>
                      </div>
                      <div className="hidden sm:block text-sm text-gray-500 max-w-md truncate">
                        <p>{build.commitMsg || 'No message'}</p>
                      </div>
                      <div className="hidden md:block flex items-center gap-2 text-sm text-gray-500">
                        <span className="font-medium">{build.project?.name || 'Unknown'}</span>
                        <span className="text-gray-300">•</span>
                        <span>{build.branch}</span>
                      </div>
                    </div>
                    <div className="flex items-center gap-4 text-sm text-gray-500 sm:ml-auto">
                      <span>{formatRelativeTime(build.createdAt)}</span>
                      {build.duration && <span>{formatDuration(build.duration)}</span>}
                      {['PENDING', 'QUEUED', 'RUNNING'].includes(build.status) && (
                        <span className="flex items-center gap-1 text-primary-600 animate-pulse">
                          <span className="w-2 h-2 rounded-full bg-primary-600" />
                          Live
                        </span>
                      )}
                    </div>
                  </div>
                </CardContent>
              </Card>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}