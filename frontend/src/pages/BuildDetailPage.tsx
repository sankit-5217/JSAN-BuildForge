import { useEffect, useState, useRef } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { ArrowLeft, RotateCcw, XCircle, Download, Package, Server, WifiOff } from 'lucide-react';
import { useBuildStore, useArtifactStore } from '../store';
import { buildsApi } from '../api/client';
import { Card, CardContent, CardHeader } from '../components/ui/Card';
import { Button } from '../components/ui/Button';
import { Badge } from '../components/ui/Badge';
import { formatDateTime, formatDuration, formatFileSize, getStatusBadge, getStatusLabel, getArtifactTypeLabel } from '../utils/format';
import { cn } from '../utils/cn';

export function BuildDetailPage() {
  const { buildId } = useParams<{ buildId: string }>();
  const navigate = useNavigate();
  const { currentBuild, setCurrentBuild, fetchBuilds, updateBuild } = useBuildStore();
  const { artifacts, isLoading: artifactsLoading, fetchArtifacts } = useArtifactStore();
  const [logs, setLogs] = useState<string>('');
  const [showCancelConfirm, setShowCancelConfirm] = useState(false);
  const [sseConnected, setSseConnected] = useState(false);
  const eventSourceRef = useRef<EventSource | null>(null);

  useEffect(() => {
    if (buildId) {
      buildsApi.get(buildId).then(res => {
        setCurrentBuild(res.data);
        if (res.data.logs) {
          setLogs(res.data.logs);
        }
      }).catch(() => navigate('/projects'));
    }
  }, [buildId, setCurrentBuild, navigate]);

  // SSE for live logs
  useEffect(() => {
    if (!currentBuild || !['PENDING', 'QUEUED', 'RUNNING'].includes(currentBuild.status)) {
      if (eventSourceRef.current) {
        eventSourceRef.current.close();
        eventSourceRef.current = null;
        setSseConnected(false);
      }
      return;
    }

    setSseConnected(false);

    // Close existing connection
    if (eventSourceRef.current) {
      eventSourceRef.current.close();
    }

    const eventSource = new EventSource(`/api/builds/${buildId}/logs/stream`);
    eventSourceRef.current = eventSource;

    eventSource.onopen = () => {
      setSseConnected(true);
      console.log('SSE connected for build:', buildId);
    };

    eventSource.addEventListener('logs', (event) => {
      try {
        const data = JSON.parse(event.data);
        if (data.content) {
          setLogs(data.content);
        }
      } catch (e) {
        console.error('Failed to parse logs event:', e);
      }
    });

    eventSource.addEventListener('status', (event) => {
      try {
        const data = JSON.parse(event.data);
        if (data.status && currentBuild) {
          // Update build status via store
          updateBuild({ ...currentBuild, status: data.status });
        }
      } catch (e) {
        console.error('Failed to parse status event:', e);
      }
    });

    eventSource.addEventListener('complete', (event) => {
      try {
        const data = JSON.parse(event.data);
        console.log('Build complete:', data);
        eventSource.close();
        eventSourceRef.current = null;
        setSseConnected(false);
        // Refresh to get final build state
        buildsApi.get(buildId!).then(res => {
          updateBuild(res.data);
          if (res.data.logs) setLogs(res.data.logs);
        });
      } catch (e) {
        console.error('Failed to parse complete event:', e);
      }
    });

    eventSource.addEventListener('error', (event) => {
      console.error('SSE error:', event);
      // SSE will auto-reconnect by default, but we can handle it
    });

    eventSource.onerror = () => {
      setSseConnected(false);
      // If SSE fails, fall back to polling
      if (eventSource.readyState === EventSource.CLOSED) {
        console.log('SSE closed, falling back to polling');
        eventSource.close();
        eventSourceRef.current = null;
        // Fallback polling will be handled by the polling effect
      }
    };

    return () => {
      eventSource.close();
      eventSourceRef.current = null;
      setSseConnected(false);
    };
  }, [buildId, currentBuild, updateBuild]);

  // Fallback polling (if SSE fails)
  useEffect(() => {
    if (!currentBuild || !['PENDING', 'QUEUED', 'RUNNING'].includes(currentBuild.status) || sseConnected) {
      return;
    }

    const interval = setInterval(async () => {
      try {
        const res = await buildsApi.get(buildId!);
        updateBuild(res.data);
        if (res.data.logs && res.data.logs !== logs) {
          setLogs(res.data.logs);
        }
        if (!['PENDING', 'QUEUED', 'RUNNING'].includes(res.data.status)) {
          // Build completed, stop polling
        }
      } catch (err) {
        console.error('Polling error:', err);
      }
    }, 3000);

    return () => clearInterval(interval);
  }, [buildId, currentBuild, updateBuild, logs, sseConnected]);

  useEffect(() => {
    if (currentBuild) {
      fetchArtifacts({ buildId: currentBuild.id });
    }
  }, [currentBuild, fetchArtifacts]);

  const handleRetry = async () => {
    if (!currentBuild || !currentBuild.projectId) return;
    const userId = localStorage.getItem('user_id') || 'cmxn67njx0000f0z33ighxd8s';
    try {
      const res = await buildsApi.create({
        projectId: currentBuild.projectId,
        branch: currentBuild.branch,
        commitSha: currentBuild.commitSha,
        commitMsg: currentBuild.commitMsg ?? undefined,
        trigger: 'MANUAL',
        triggeredById: userId,
      });
      navigate(`/builds/${res.data.id}`);
    } catch (err) {
      alert('Failed to retry build');
    }
  };

  const handleCancel = async () => {
    if (!currentBuild) return;
    try {
      await buildsApi.cancel(currentBuild.id);
      setShowCancelConfirm(false);
    } catch (err) {
      alert('Failed to cancel build');
    }
  };

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'SUCCESS': return 'bg-green-500';
      case 'FAILED': return 'bg-red-500';
      case 'RUNNING': return 'bg-blue-500 animate-pulse';
      case 'QUEUED': return 'bg-yellow-500';
      case 'PENDING': return 'bg-gray-500';
      case 'CANCELLED': return 'bg-gray-500';
      default: return 'bg-gray-500';
    }
  };

  if (!currentBuild) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-primary-600" />
      </div>
    );
  }

  const worker = currentBuild.worker;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center gap-4">
        <Button variant="ghost" size="sm" onClick={() => navigate(`/projects/${currentBuild.projectId}`)}>
          <ArrowLeft className="h-4 w-4 mr-1" />
          Back
        </Button>
        <div className="flex-1">
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-bold text-gray-900">Build #{currentBuild.number}</h1>
            <Badge variant={getStatusBadge(currentBuild.status) as any} className="text-base px-3 py-1">
              <span className={cn('w-2 h-2 rounded-full mr-1.5', getStatusColor(currentBuild.status))} />
              {getStatusLabel(currentBuild.status)}
            </Badge>
          </div>
          <p className="text-gray-500 mt-1">
            {currentBuild.project?.name} • {currentBuild.branch} • {currentBuild.commitSha.slice(0, 8)}
          </p>
        </div>
        <div className="flex items-center gap-2">
          {['PENDING', 'QUEUED', 'RUNNING'].includes(currentBuild.status) && (
            <Button variant="danger" size="sm" onClick={() => setShowCancelConfirm(true)}>
              <XCircle className="h-4 w-4 mr-2" />
              Cancel
            </Button>
          )}
          {['SUCCESS', 'FAILED', 'CANCELLED'].includes(currentBuild.status) && (
            <Button variant="secondary" size="sm" onClick={handleRetry}>
              <RotateCcw className="h-4 w-4 mr-2" />
              Retry
            </Button>
          )}
        </div>
      </div>

      <div className="grid gap-4 md:grid-cols-4">
        <Card>
          <CardContent className="p-4">
            <p className="text-sm text-gray-500">Trigger</p>
            <p className="font-mono text-lg font-medium">{currentBuild.trigger}</p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4">
            <p className="text-sm text-gray-500">Started</p>
            <p className="font-medium">{currentBuild.startedAt ? formatDateTime(currentBuild.startedAt) : '—'}</p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4">
            <p className="text-sm text-gray-500">Finished</p>
            <p className="font-medium">{currentBuild.finishedAt ? formatDateTime(currentBuild.finishedAt) : '—'}</p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4">
            <p className="text-sm text-gray-500">Duration</p>
            <p className="font-medium">{formatDuration(currentBuild.duration)}</p>
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2 space-y-6">
          <Card>
            <CardHeader>
              <h2 className="text-lg font-semibold">Commit Information</h2>
            </CardHeader>
            <CardContent className="space-y-3">
              <div className="grid gap-2 sm:grid-cols-2">
                <div>
                  <p className="text-sm text-gray-500">Branch</p>
                  <p className="font-mono font-medium">{currentBuild.branch}</p>
                </div>
                <div>
                  <p className="text-sm text-gray-500">Commit SHA</p>
                  <p className="font-mono text-sm">{currentBuild.commitSha}</p>
                </div>
              </div>
              {currentBuild.commitMsg && (
                <div>
                  <p className="text-sm text-gray-500">Message</p>
                  <p className="font-medium whitespace-pre-wrap">{currentBuild.commitMsg}</p>
                </div>
              )}
              <div>
                <p className="text-sm text-gray-500">Triggered by</p>
                <p className="font-medium">{currentBuild.triggeredBy?.name || currentBuild.triggeredBy?.email || 'Unknown'}</p>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <h2 className="text-lg font-semibold">Build Logs</h2>
              <div className="flex items-center gap-2">
                {['PENDING', 'QUEUED', 'RUNNING'].includes(currentBuild.status) && (
                  <span className="flex items-center gap-1 text-sm" style={{ color: sseConnected ? '#22c55e' : '#ef4444' }}>
                    <span className={cn('w-2 h-2 rounded-full animate-pulse', sseConnected ? 'bg-green-500' : 'bg-red-500')} />
                    {sseConnected ? 'Live (SSE)' : 'Reconnecting...'}
                  </span>
                )}
                {['SUCCESS', 'FAILED', 'CANCELLED'].includes(currentBuild.status) && (
                  <span className="flex items-center gap-1 text-sm text-gray-500">
                    <WifiOff className="h-3.5 w-3.5" />
                    Completed
                  </span>
                )}
                <Button variant="ghost" size="sm" onClick={() => fetchBuilds({ projectId: currentBuild.projectId })}>
                  <RotateCcw className="h-4 w-4" />
                </Button>
              </div>
            </CardHeader>
            <CardContent className="p-0">
              <pre className="p-4 font-mono text-sm bg-gray-900 text-gray-100 overflow-x-auto max-h-96 scrollbar-thin">
                {logs || currentBuild.logs || (currentBuild.status === 'PENDING' ? 'Build is pending...' : 'No logs available yet.')}
              </pre>
            </CardContent>
          </Card>
        </div>

        <div className="space-y-6">
          {worker && (
            <Card>
              <CardHeader>
                <h2 className="text-lg font-semibold">Worker</h2>
              </CardHeader>
              <CardContent className="space-y-2">
                <div className="flex items-center gap-2">
                  <Server className="h-5 w-5 text-gray-400" />
                  <span className="font-medium">{worker.name}</span>
                </div>
                <Badge variant={getStatusBadge(worker.status) as any}>
                  {getStatusLabel(worker.status)}
                </Badge>
                <div className="text-sm text-gray-500">
                  Load: {worker.currentLoad}/{worker.maxParallel}
                </div>
              </CardContent>
            </Card>
          )}

          <Card>
            <CardHeader>
              <h2 className="text-lg font-semibold flex items-center gap-2">
                <Package className="h-5 w-5" />
                Artifacts ({artifacts.length})
              </h2>
            </CardHeader>
            <CardContent>
              {artifactsLoading ? (
                <div className="py-4 text-center">
                  <div className="animate-spin rounded-full h-6 w-6 border-b-2 border-primary-600 mx-auto" />
                </div>
              ) : artifacts.length === 0 ? (
                <p className="text-sm text-gray-500 text-center py-4">No artifacts yet</p>
              ) : (
                <div className="space-y-2">
                  {artifacts.map((artifact) => (
                    <div key={artifact.id} className="flex items-center justify-between p-3 bg-gray-50 rounded-lg">
                      <div className="flex items-center gap-3">
                        <Package className="h-5 w-5 text-gray-400" />
                        <div>
                          <p className="font-medium text-sm">{artifact.name}</p>
                          <p className="text-xs text-gray-500">{getArtifactTypeLabel(artifact.type)}</p>
                        </div>
                      </div>
                      <div className="flex items-center gap-2">
                        <span className="text-xs text-gray-500">{artifact.fileSize ? formatFileSize(Number(artifact.fileSize)) : ''}</span>
                        <Button variant="ghost" size="sm">
                          <Download className="h-4 w-4" />
                        </Button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>

          {currentBuild.error && (
            <Card className="border-red-200">
              <CardHeader>
                <h2 className="text-lg font-semibold text-red-600">Error</h2>
              </CardHeader>
              <CardContent>
                <pre className="p-3 bg-red-50 text-red-800 rounded text-sm overflow-x-auto">
                  {currentBuild.error}
                </pre>
              </CardContent>
            </Card>
          )}
        </div>
      </div>

      {showCancelConfirm && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50" onClick={() => setShowCancelConfirm(false)}>
          <Card className="w-full max-w-md" onClick={(e) => e.stopPropagation()}>
            <CardHeader>
              <h2 className="text-xl font-semibold">Cancel Build?</h2>
            </CardHeader>
            <CardContent className="space-y-4">
              <p>Are you sure you want to cancel build #{currentBuild.number}? This action cannot be undone.</p>
              <div className="flex gap-3">
                <Button variant="secondary" onClick={() => setShowCancelConfirm(false)} className="flex-1">
                  No, Keep Running
                </Button>
                <Button variant="danger" onClick={handleCancel} className="flex-1">
                  Yes, Cancel Build
                </Button>
              </div>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}