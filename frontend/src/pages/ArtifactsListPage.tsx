import { useEffect, useState } from 'react';
import { Package, RotateCcw, Download, Search } from 'lucide-react';
import { useArtifactStore } from '../store';
import { Card, CardContent } from '../components/ui/Card';
import { Button } from '../components/ui/Button';
import { Badge } from '../components/ui/Badge';
import { formatRelativeTime, formatFileSize } from '../utils/format';

export function ArtifactsListPage() {
  const { artifacts, isLoading, error, fetchArtifacts } = useArtifactStore();
  const [search, setSearch] = useState('');
  const [typeFilter, setTypeFilter] = useState<string>('');

  useEffect(() => {
    fetchArtifacts();
  }, [fetchArtifacts]);

  const filteredArtifacts = artifacts.filter((artifact) => {
    const matchesSearch = artifact.name.toLowerCase().includes(search.toLowerCase()) ||
      artifact.project?.name.toLowerCase().includes(search.toLowerCase());
    const matchesType = !typeFilter || artifact.type === typeFilter;
    return matchesSearch && matchesType;
  });

  const typeOptions = [
    { value: '', label: 'All Types' },
    { value: 'APK', label: 'APK' },
    { value: 'AAB', label: 'AAB' },
    { value: 'IPA', label: 'IPA' },
    { value: 'ZIP', label: 'ZIP' },
    { value: 'TAR_GZ', label: 'Tarball' },
    { value: 'OTHER', label: 'Other' },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Artifacts</h1>
          <p className="text-gray-500 mt-1">Browse and download build artifacts</p>
        </div>
        <Button variant="secondary" onClick={() => fetchArtifacts()}>
          <RotateCcw className="h-4 w-4 mr-2" />
          Refresh
        </Button>
      </div>

      <Card>
        <CardContent className="p-4 space-y-4">
          <div className="flex flex-col sm:flex-row gap-4">
            <div className="relative flex-1">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-5 w-5 text-gray-400" />
              <input
                type="text"
                placeholder="Search artifacts (name, project)..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="w-full pl-10 pr-4 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
              />
            </div>
            <select
              value={typeFilter}
              onChange={(e) => setTypeFilter(e.target.value)}
              className="w-full sm:w-48 px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
            >
              {typeOptions.map((opt) => (
                <option key={opt.value} value={opt.value}>{opt.label}</option>
              ))}
            </select>
          </div>
        </CardContent>
      </Card>

      {isLoading ? (
        <Card>
          <CardContent className="py-12 text-center">
            <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-primary-600 mx-auto" />
            <p className="mt-4 text-gray-500">Loading artifacts...</p>
          </CardContent>
        </Card>
      ) : error ? (
        <Card className="border-red-200">
          <CardContent className="py-8 text-center">
            <p className="text-red-600">{error}</p>
            <Button variant="secondary" onClick={() => fetchArtifacts()} className="mt-4">Retry</Button>
          </CardContent>
        </Card>
      ) : filteredArtifacts.length === 0 ? (
        <Card>
          <CardContent className="py-12 text-center">
            <Package className="h-12 w-12 text-gray-300 mx-auto mb-4" />
            <h3 className="text-lg font-medium text-gray-900">No artifacts found</h3>
            <p className="text-gray-500 mt-1">{search || typeFilter ? 'Try adjusting your filters' : 'No artifacts have been uploaded yet'}</p>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-3">
          {filteredArtifacts.map((artifact) => (
            <Card key={artifact.id} className="hover:shadow-md transition-shadow">
              <CardContent className="p-4">
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
                  <div className="flex items-center gap-4 min-w-0">
                    <div className="p-2 bg-primary-100 rounded-lg">
                      <Package className="h-6 w-6 text-primary-600" />
                    </div>
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-medium text-gray-900 truncate max-w-md">{artifact.name}</span>
                        <Badge variant="gray">{artifact.type}</Badge>
                      </div>
                      <p className="text-sm text-gray-500">
                        {artifact.project?.name || 'Unknown project'} • Build #{artifact.build?.number}
                      </p>
                    </div>
                  </div>
                  <div className="flex items-center gap-4 text-sm text-gray-500 sm:ml-auto">
                    <span className="flex items-center gap-1">
                      <Download className="h-3.5 w-3.5" />
                      {formatFileSize(artifact.fileSize)}
                    </span>
                    <span>{formatRelativeTime(artifact.createdAt)}</span>
                    <a
                      href={artifact.filePath}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-primary-600 hover:text-primary-700 font-medium flex items-center gap-1"
                    >
                      <Download className="h-4 w-4" />
                      Download
                    </a>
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