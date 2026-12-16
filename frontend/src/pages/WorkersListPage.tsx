import { useEffect } from 'react';
import { Server, RotateCcw, Activity, Cpu } from 'lucide-react';
import { useWorkerStore } from '../store';
import { Card, CardContent } from '../components/ui/Card';
import { Button } from '../components/ui/Button';
import { Badge } from '../components/ui/Badge';
import { formatRelativeTime } from '../utils/format';

export function WorkersListPage() {
  const { workers, isLoading, error, fetchWorkers } = useWorkerStore();

  useEffect(() => {
    fetchWorkers();
  }, [fetchWorkers]);

  const getStatusBadge = (status: string) => {
    switch (status) {
      case 'ONLINE': return 'success';
      case 'OFFLINE': return 'secondary';
      case 'BUSY': return 'warning';
      case 'MAINTENANCE': return 'info';
      default: return 'secondary';
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Workers</h1>
          <p className="text-gray-500 mt-1">Manage and monitor build workers</p>
        </div>
        <Button variant="secondary" onClick={() => fetchWorkers()}>
          <RotateCcw className="h-4 w-4 mr-2" />
          Refresh
        </Button>
      </div>

      {isLoading ? (
        <Card>
          <CardContent className="py-12 text-center">
            <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-primary-600 mx-auto" />
            <p className="mt-4 text-gray-500">Loading workers...</p>
          </CardContent>
        </Card>
      ) : error ? (
        <Card className="border-red-200">
          <CardContent className="py-8 text-center">
            <p className="text-red-600">{error}</p>
            <Button variant="secondary" onClick={() => fetchWorkers()} className="mt-4">Retry</Button>
          </CardContent>
        </Card>
      ) : workers.length === 0 ? (
        <Card>
          <CardContent className="py-12 text-center">
            <Server className="h-12 w-12 text-gray-300 mx-auto mb-4" />
            <h3 className="text-lg font-medium text-gray-900">No workers registered</h3>
            <p className="text-gray-500 mt-1">Workers will appear here when they connect to the platform</p>
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {workers.map((worker) => (
            <Card key={worker.id} className="hover:shadow-md transition-shadow">
              <CardContent className="p-5">
                <div className="flex items-start justify-between gap-4">
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <span className="font-medium text-gray-900 truncate">{worker.name}</span>
                      <Badge variant={getStatusBadge(worker.status) as any}>
                        {worker.status}
                      </Badge>
                    </div>
                    <p className="text-sm text-gray-500 mt-1 font-mono">{worker.id.slice(0, 12)}...</p>
                    {worker.capabilities && worker.capabilities.length > 0 && (
                      <p className="text-sm text-gray-500 mt-0.5">
                        {worker.capabilities.join(', ')}
                      </p>
                    )}
                  </div>
                  <div className="text-right">
                    {worker.lastSeen && (
                      <p className="text-xs text-gray-500">Last seen: {formatRelativeTime(worker.lastSeen)}</p>
                    )}
                  </div>
                </div>

                <div className="mt-4 grid grid-cols-3 gap-4 text-center">
                  <div className="p-3 bg-gray-50 rounded-lg">
                    <Cpu className="h-4 w-4 mx-auto text-gray-400 mb-1" />
                    <p className="text-2xl font-bold text-gray-900">{worker.currentLoad ?? 0}</p>
                    <p className="text-xs text-gray-500">Current Load</p>
                  </div>
                  <div className="p-3 bg-gray-50 rounded-lg">
                    <Activity className="h-4 w-4 mx-auto text-gray-400 mb-1" />
                    <p className="text-2xl font-bold text-gray-900">{worker.maxParallel ?? 0}</p>
                    <p className="text-xs text-gray-500">Max Parallel</p>
                  </div>
                  <div className="p-3 bg-gray-50 rounded-lg">
                    <Server className="h-4 w-4 mx-auto text-gray-400 mb-1" />
                    <p className="text-2xl font-bold text-gray-900">
                      {worker.maxParallel ? Math.round(((worker.currentLoad ?? 0) / worker.maxParallel) * 100) : 0}%
                    </p>
                    <p className="text-xs text-gray-500">Utilization</p>
                  </div>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}