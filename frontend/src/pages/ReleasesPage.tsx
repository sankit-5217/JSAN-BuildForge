import { useState, useEffect } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { artifactsApi } from '../api/client';
import { useProjectStore, useReleasesStore, useArtifactStore, useUIStore } from '../store';
import { formatRelativeTime, getStatusBadge, getArtifactTypeLabel } from '../utils/format';

export function ReleasesPage() {
  const navigate = useNavigate();
  const { projectId, releaseId } = useParams<{ projectId: string; releaseId: string }>();
  const { projects, fetchProjects } = useProjectStore();
  const { releases, fetchReleases, createRelease, deleteRelease, publishRelease, archiveRelease } = useReleasesStore();
  const { artifacts, fetchArtifacts } = useArtifactStore();
  const { setLoading, setError, clearError } = useUIStore();

  const [showCreateModal, setShowCreateModal] = useState(false);
  const [showDeleteConfirm, setShowDeleteConfirm] = useState<string | null>(null);
  const [formData, setFormData] = useState({
    version: '',
    title: '',
    changelog: '',
    artifactIds: [] as string[],
    status: 'DRAFT' as 'DRAFT' | 'PUBLISHED' | 'ARCHIVED',
  });
  const [filterStatus, setFilterStatus] = useState<string>('');
  const [filterVersion, setFilterVersion] = useState('');

  useEffect(() => {
    fetchProjects();
  }, [fetchProjects]);

  useEffect(() => {
    if (projectId) {
      fetchArtifacts({ projectId, limit: 100 });
      fetchReleases({ projectId, status: filterStatus || undefined });
    } else if (!releaseId) {
      // Global releases view
      fetchReleases({ status: filterStatus || undefined });
    }
  }, [projectId, releaseId, filterStatus, fetchArtifacts, fetchReleases]);

  // If viewing a specific release detail
  const release = releaseId ? releases.find(r => r.id === releaseId) : null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!projectId) return;

    clearError();
    setLoading(true);
    try {
      await createRelease({
        projectId,
        version: formData.version,
        title: formData.title || undefined,
        changelog: formData.changelog || undefined,
        artifactIds: formData.artifactIds.length > 0 ? formData.artifactIds : undefined,
        status: formData.status,
        createdById: 'current-user', // TODO: get from auth
      });
      setShowCreateModal(false);
      resetForm();
    } catch (err: any) {
      setError(err.response?.data?.message || 'Failed to create release');
    } finally {
      setLoading(false);
    }
  };

  const handlePublish = async (id: string) => {
    try {
      await publishRelease(id);
    } catch (err: any) {
      setError(err.response?.data?.message || 'Failed to publish release');
    }
  };

  const handleArchive = async (id: string) => {
    try {
      await archiveRelease(id);
    } catch (err: any) {
      setError(err.response?.data?.message || 'Failed to archive release');
    }
  };

  const handleDelete = async (id: string) => {
    try {
      await deleteRelease(id);
      setShowDeleteConfirm(null);
    } catch (err: any) {
      setError(err.response?.data?.message || 'Failed to delete release');
    }
  };

  const resetForm = () => {
    setFormData({
      version: '',
      title: '',
      changelog: '',
      artifactIds: [],
      status: 'DRAFT',
    });
  };

  const filteredReleases = releases.filter((r: typeof releases[0]) => {
    if (filterVersion && !r.version.toLowerCase().includes(filterVersion.toLowerCase())) return false;
    return true;
  });

  const project = projectId ? projects.find(p => p.id === projectId) : null;

  if (projectId && !project) {
    return <div className="p-6 text-center text-gray-500">Loading project...</div>;
  }

  // Release detail view
  if (releaseId && release) {
    return (
      <div className="p-6 space-y-6 max-w-4xl">
        <div className="flex justify-between items-start">
          <div>
            <nav className="flex gap-2 text-sm text-gray-500 mb-2" aria-label="Breadcrumb">
              <a href="/releases" className="hover:text-gray-700">All Releases</a>
              <span>/</span>
              <a href={`/projects/${release.project?.id || ''}/releases`} className="hover:text-gray-700">
                {release.project?.name}
              </a>
              <span>/</span>
              <span className="text-gray-900">{release.version}</span>
            </nav>
            <h1 className="text-2xl font-bold text-gray-900">{release.title || release.version}</h1>
            <div className="flex items-center gap-4 mt-2">
              {getStatusBadge(release.status)}
              <span className="text-sm text-gray-500">Created {formatRelativeTime(release.createdAt)}</span>
              {release.publishedAt && (
                <span className="text-sm text-gray-500">Published {formatRelativeTime(release.publishedAt)}</span>
              )}
            </div>
          </div>
          <div className="flex gap-2">
            {release.status === 'DRAFT' && (
              <button onClick={() => handlePublish(release.id)} className="btn-success">
                Publish
              </button>
            )}
            {release.status === 'PUBLISHED' && (
              <button onClick={() => handleArchive(release.id)} className="btn-warning">
                Archive
              </button>
            )}
            <button onClick={() => setShowDeleteConfirm(release.id)} className="btn-danger">
              Delete
            </button>
          </div>
        </div>

        {release.changelog && (
          <div className="bg-gray-50 rounded-lg p-6 prose prose-sm max-w-none">
            <h2 className="text-lg font-semibold mb-3">Changelog</h2>
            <div className="whitespace-pre-wrap">{release.changelog}</div>
          </div>
        )}

        <div className="bg-white rounded-lg shadow overflow-hidden">
          <div className="px-6 py-4 border-b border-gray-200">
            <h2 className="text-lg font-semibold">Artifacts ({release.artifacts?.length || 0})</h2>
          </div>
          {release.artifacts && release.artifacts.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead className="bg-gray-50">
                  <tr>
                    <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Name</th>
                    <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Type</th>
                    <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Size</th>
                    <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Build</th>
                    <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Uploaded</th>
                    <th className="px-6 py-3 text-right text-xs font-medium text-gray-500 uppercase tracking-wider">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-200">
                  {release.artifacts.map((ra) => (
                    <tr key={ra.id} className="hover:bg-gray-50">
                      <td className="px-6 py-4">
                        <span className="font-mono text-sm text-gray-900">{ra.artifact.name}</span>
                      </td>
                      <td className="px-6 py-4">{getArtifactTypeLabel(ra.artifact.type)}</td>
                      <td className="px-6 py-4 text-sm text-gray-500">
                        {(Number(ra.artifact.fileSize) / 1024 / 1024).toFixed(2)} MB
                      </td>
                      <td className="px-6 py-4 text-sm text-gray-500">
                        #{ra.artifact.build?.number || '—'}
                      </td>
                      <td className="px-6 py-4 text-sm text-gray-500">
                        {formatRelativeTime(ra.artifact.createdAt)}
                      </td>
                      <td className="px-6 py-4 text-right text-sm">
                        <button
                          onClick={() => artifactsApi.getDownloadUrl(ra.artifact.id).then(r => window.open(r.data.downloadUrl, '_blank'))}
                          className="btn-secondary text-sm"
                        >
                          Download
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="p-6 text-center text-gray-500">No artifacts in this release</div>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="p-6 space-y-6">
      <div className="flex justify-between items-center">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">
            {project ? `Releases - ${project.name}` : 'All Releases'}
          </h1>
          <p className="text-gray-500 mt-1">
            {project ? 'Manage releases for this project' : 'View and manage releases across all projects'}
          </p>
        </div>
        {projectId && (
          <button
            onClick={() => setShowCreateModal(true)}
            className="btn-primary"
            disabled={artifacts.length === 0}
          >
            Create Release
          </button>
        )}
      </div>

      {/* Filters */}
      <div className="flex gap-4 flex-wrap">
        <input
          type="text"
          placeholder="Filter by version..."
          value={filterVersion}
          onChange={(e) => setFilterVersion(e.target.value)}
          className="input flex-1 min-w-[200px]"
        />
        <select
          value={filterStatus}
          onChange={(e) => setFilterStatus(e.target.value)}
          className="input w-[180px]"
        >
          <option value="">All Statuses</option>
          <option value="DRAFT">Draft</option>
          <option value="PUBLISHED">Published</option>
          <option value="ARCHIVED">Archived</option>
        </select>
      </div>

      {/* Releases Table */}
      <div className="bg-white rounded-lg shadow overflow-hidden">
        {filteredReleases.length === 0 ? (
          <div className="p-12 text-center text-gray-500">
            <svg className="mx-auto h-12 w-12 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 11H5m14 0a2 2 0 012 2v6a2 2 0 01-2 2H5a2 2 0 01-2-2v-6a2 2 0 012-2m14 0V9a2 2 0 00-2-2M5 11V9a2 2 0 012-2m0 0V5a2 2 0 012-2h6a2 2 0 012 2v2M7 7h10" />
            </svg>
            <p className="mt-2 text-lg">No releases found</p>
            <p className="text-sm">Create your first release to get started</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead className="bg-gray-50">
                <tr>
                  <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Version</th>
                  <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Title</th>
                  <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Status</th>
                  <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Artifacts</th>
                  <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Published</th>
                  <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Created</th>
                  <th className="px-6 py-3 text-right text-xs font-medium text-gray-500 uppercase tracking-wider">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-200">
                {filteredReleases.map((release) => (
                  <tr key={release.id} className="hover:bg-gray-50">
                    <td className="px-6 py-4 whitespace-nowrap">
                      <span className="font-mono text-sm font-medium text-gray-900">{release.version}</span>
                    </td>
                    <td className="px-6 py-4">
                      <div className="text-sm text-gray-900">{release.title || '—'}</div>
                      {release.changelog && (
                        <div className="text-sm text-gray-500 line-clamp-1 max-w-xs mt-1">
                          {release.changelog}
                        </div>
                      )}
                    </td>
                    <td className="px-6 py-4 whitespace-nowrap">
                      {getStatusBadge(release.status)}
                    </td>
                    <td className="px-6 py-4 whitespace-nowrap">
                      <span className="text-sm text-gray-500">{release.artifacts?.length || 0} artifact(s)</span>
                    </td>
                    <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-500">
                      {release.publishedAt ? formatRelativeTime(release.publishedAt) : '—'}
                    </td>
                    <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-500">
                      {formatRelativeTime(release.createdAt)}
                    </td>
                    <td className="px-6 py-4 whitespace-nowrap text-right text-sm font-medium space-x-2">
                      <button
                        onClick={() => navigate(`/releases/${release.id}`)}
                        className="text-blue-600 hover:text-blue-900"
                      >
                        View
                      </button>
                      {release.status === 'DRAFT' && (
                        <button
                          onClick={() => handlePublish(release.id)}
                          className="text-green-600 hover:text-green-900"
                        >
                          Publish
                        </button>
                      )}
                      {release.status === 'PUBLISHED' && (
                        <button
                          onClick={() => handleArchive(release.id)}
                          className="text-yellow-600 hover:text-yellow-900"
                        >
                          Archive
                        </button>
                      )}
                      <button
                        onClick={() => setShowDeleteConfirm(release.id)}
                        className="text-red-600 hover:text-red-900"
                      >
                        Delete
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Create Release Modal */}
      {showCreateModal && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-lg shadow-xl max-w-2xl w-full max-h-[90vh] overflow-y-auto">
            <div className="p-6 border-b">
              <h2 className="text-xl font-semibold">Create Release</h2>
            </div>
            <form onSubmit={handleSubmit} className="p-6 space-y-4">
              <div>
                <label className="label">Version *</label>
                <input
                  type="text"
                  value={formData.version}
                  onChange={(e) => setFormData({ ...formData, version: e.target.value })}
                  className="input"
                  placeholder="e.g., 1.0.0"
                  required
                />
              </div>
              <div>
                <label className="label">Title</label>
                <input
                  type="text"
                  value={formData.title}
                  onChange={(e) => setFormData({ ...formData, title: e.target.value })}
                  className="input"
                  placeholder="Release title (optional)"
                />
              </div>
              <div>
                <label className="label">Changelog (Markdown)</label>
                <textarea
                  value={formData.changelog}
                  onChange={(e) => setFormData({ ...formData, changelog: e.target.value })}
                  className="input font-mono text-sm"
                  rows={6}
                  placeholder="## What's Changed
- Feature: New feature description
- Fix: Bug fix description
- Docs: Documentation updates"
                />
              </div>
              <div>
                <label className="label">Artifacts to Include</label>
                <div className="space-y-2 max-h-60 overflow-y-auto border rounded p-3">
                  {artifacts.length === 0 ? (
                    <p className="text-sm text-gray-500 text-center py-4">No artifacts available. Run a build first.</p>
                  ) : (
                    artifacts.map((artifact: typeof artifacts[0]) => (
                      <label key={artifact.id} className="flex items-center gap-2 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={formData.artifactIds.includes(artifact.id)}
                          onChange={(e) => setFormData({
                            ...formData,
                            artifactIds: e.target.checked
                              ? [...formData.artifactIds, artifact.id]
                              : formData.artifactIds.filter(id => id !== artifact.id)
                          })}
                        />
                        <span className="text-sm">{artifact.name}</span>
                        <span className="ml-auto">{getArtifactTypeLabel(artifact.type)}</span>
                        <span className="text-xs text-gray-500">Build #{artifact.build?.number}</span>
                      </label>
                    ))
                  )}
                </div>
              </div>
              <div>
                <label className="label">Status</label>
                <select
                  value={formData.status}
                  onChange={(e) => setFormData({ ...formData, status: e.target.value as any })}
                  className="input"
                >
                  <option value="DRAFT">Draft</option>
                  <option value="PUBLISHED">Published</option>
                </select>
              </div>
              <div className="flex justify-end gap-3 pt-4 border-t">
                <button
                  type="button"
                  onClick={() => { setShowCreateModal(false); resetForm(); }}
                  className="btn-secondary"
                >
                  Cancel
                </button>
                <button type="submit" className="btn-primary" disabled={!formData.version}>
                  Create Release
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Delete Confirmation Modal */}
      {showDeleteConfirm && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-lg shadow-xl max-w-md w-full p-6">
            <h3 className="text-lg font-semibold mb-2">Delete Release</h3>
            <p className="text-gray-600 mb-6">Are you sure you want to delete this release? This action cannot be undone.</p>
            <div className="flex justify-end gap-3">
              <button
                onClick={() => setShowDeleteConfirm(null)}
                className="btn-secondary"
              >
                Cancel
              </button>
              <button
                onClick={() => handleDelete(showDeleteConfirm)}
                className="btn-danger"
              >
                Delete
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}