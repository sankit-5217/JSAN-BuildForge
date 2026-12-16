import React, { useEffect, useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { ArrowLeft, Play, Settings, RotateCcw, Users, UserPlus, Trash2, Edit2 } from 'lucide-react';
import { useProjectStore, useBuildStore } from '../store';
import { projectsApi, buildsApi, projectMembersApi } from '../api/client';
import { Card, CardContent, CardHeader } from '../components/ui/Card';
import { Button } from '../components/ui/Button';
import { Input } from '../components/ui/Input';
import { Badge } from '../components/ui/Badge';
import { formatRelativeTime, formatDuration, getStatusBadge, getStatusLabel, getRoleBadge } from '../utils/format';
import { cn } from '../utils/cn';

export function ProjectDetailPage() {
  const { projectId } = useParams<{ projectId: string }>();
  const navigate = useNavigate();
  const { currentProject, setCurrentProject, updateProject } = useProjectStore();
  const { builds, isLoading: buildsLoading, fetchBuilds: fetchBuildsStore, addBuild: addBuildStore } = useBuildStore();
  const [showBuildModal, setShowBuildModal] = useState(false);
  const [buildForm, setBuildForm] = useState({ branch: 'main', commitSha: '', commitMsg: '' });
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [activeTab, setActiveTab] = useState<'builds' | 'settings' | 'members'>('builds');

  // Members state
  const [members, setMembers] = useState<any[]>([]);
  const [membersLoading, setMembersLoading] = useState(false);
  const [showInviteModal, setShowInviteModal] = useState(false);
  const [inviteForm, setInviteForm] = useState({ email: '', role: 'DEVELOPER' });
  const [inviteSubmitting, setInviteSubmitting] = useState(false);
  const [editingMemberId, setEditingMemberId] = useState<string | null>(null);
  const [editRole, setEditRole] = useState<'OWNER' | 'ADMIN' | 'DEVELOPER' | 'VIEWER'>('DEVELOPER');

  useEffect(() => {
    if (projectId) {
      if (!currentProject || currentProject.id !== projectId) {
        projectsApi.get(projectId).then(res => {
          setCurrentProject(res.data);
        }).catch(() => navigate('/projects'));
      }
      fetchBuildsStore({ projectId });
    }
  }, [projectId, currentProject, setCurrentProject, fetchBuildsStore, navigate]);

  useEffect(() => {
    if (!projectId || activeTab !== 'builds') return;
    const interval = setInterval(() => {
      fetchBuildsStore({ projectId });
    }, 5000);
    return () => clearInterval(interval);
  }, [projectId, activeTab, fetchBuildsStore]);

  // Fetch members when projectId changes or members tab is active
  useEffect(() => {
    if (projectId && activeTab === 'members') {
      setMembersLoading(true);
      projectMembersApi.list(projectId).then(res => {
        setMembers(res.data);
        setMembersLoading(false);
      }).catch(() => setMembersLoading(false));
    }
  }, [projectId, activeTab]);

  const handleInviteMember = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!inviteForm.email.trim() || !projectId) return;

    setInviteSubmitting(true);
    try {
      // For now, we'll use a mock userId since we don't have user lookup by email
      // In real app, you'd look up user by email first
      const mockUserId = 'user-' + Date.now(); // TODO: replace with actual user lookup
      const res = await projectMembersApi.add(projectId, { userId: mockUserId, role: inviteForm.role as any });
      setMembers(prev => [...prev, res.data]);
      setShowInviteModal(false);
      setInviteForm({ email: '', role: 'DEVELOPER' });
    } catch (err: any) {
      alert(err.response?.data?.error || 'Failed to invite member');
    } finally {
      setInviteSubmitting(false);
    }
  };

  const handleUpdateMemberRole = async (memberId: string, role: 'OWNER' | 'ADMIN' | 'DEVELOPER' | 'VIEWER') => {
    if (!projectId) return;
    try {
      const res = await projectMembersApi.update(projectId, memberId, { role });
      setMembers(prev => prev.map(m => m.id === memberId ? res.data : m));
      setEditingMemberId(null);
    } catch (err: any) {
      alert(err.response?.data?.error || 'Failed to update member role');
    }
  };

  const handleRemoveMember = async (memberId: string) => {
    if (!projectId || !confirm('Remove this member from the project?')) return;
    try {
      await projectMembersApi.remove(projectId, memberId);
      setMembers(prev => prev.filter(m => m.id !== memberId));
    } catch (err: any) {
      alert(err.response?.data?.error || 'Failed to remove member');
    }
  };

  const handleTriggerBuild = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!buildForm.commitSha.trim()) return;

    // Get current user ID from localStorage (set during login - Week 6)
    const userId = localStorage.getItem('user_id') || 'cmxn67njx0000f0z33ighxd8s';

    setIsSubmitting(true);
    try {
      const response = await buildsApi.create({
        projectId: projectId!,
        branch: buildForm.branch,
        commitSha: buildForm.commitSha,
        commitMsg: buildForm.commitMsg,
        trigger: 'MANUAL',
        triggeredById: userId,
      });
      addBuildStore(response.data);
      setShowBuildModal(false);
      setBuildForm({ branch: 'main', commitSha: '', commitMsg: '' });
    } catch (err) {
      alert('Failed to trigger build');
    } finally {
      setIsSubmitting(false);
    }
  };

  if (!currentProject) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-primary-600" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center gap-4">
        <Button variant="ghost" size="sm" onClick={() => navigate('/projects')}>
          <ArrowLeft className="h-4 w-4 mr-1" />
          Back
        </Button>
        <div className="flex-1">
          <h1 className="text-2xl font-bold text-gray-900">{currentProject.name}</h1>
          <p className="text-gray-500">{currentProject.slug}</p>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant={currentProject.isActive ? 'success' : 'gray'}>
            {currentProject.isActive ? 'Active' : 'Inactive'}
          </Badge>
          <Button variant="ghost" size="sm" onClick={() => setActiveTab('settings')}>
            <Settings className="h-4 w-4" />
          </Button>
        </div>
      </div>

      <div className="border-b border-gray-200">
        <nav className="flex gap-4" aria-label="Project tabs">
          <button
            onClick={() => setActiveTab('builds')}
            className={cn(
              'pb-3 px-1 text-sm font-medium border-b-2 transition-colors',
              activeTab === 'builds'
                ? 'border-primary-600 text-primary-600'
                : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
            )}
          >
            Builds
          </button>
          <button
            onClick={() => setActiveTab('members')}
            className={cn(
              'pb-3 px-1 text-sm font-medium border-b-2 transition-colors',
              activeTab === 'members'
                ? 'border-primary-600 text-primary-600'
                : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
            )}
          >
            Members
          </button>
          <button
            onClick={() => setActiveTab('settings')}
            className={cn(
              'pb-3 px-1 text-sm font-medium border-b-2 transition-colors',
              activeTab === 'settings'
                ? 'border-primary-600 text-primary-600'
                : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
            )}
          >
            Settings
          </button>
        </nav>
      </div>

      {activeTab === 'builds' && (
        <div className="space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
            <div>
              <h2 className="text-lg font-semibold">Build History</h2>
              <p className="text-sm text-gray-500">{builds.length} builds</p>
            </div>
            <Button onClick={() => setShowBuildModal(true)}>
              <Play className="h-4 w-4 mr-2" />
              Trigger Build
            </Button>
          </div>

          {buildsLoading ? (
            <Card>
              <CardContent className="py-12 text-center">
                <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-primary-600 mx-auto" />
              </CardContent>
            </Card>
          ) : builds.length === 0 ? (
            <Card>
              <CardContent className="py-12 text-center">
                <Play className="h-12 w-12 text-gray-300 mx-auto mb-4" />
                <h3 className="text-lg font-medium text-gray-900">No builds yet</h3>
                <p className="text-gray-500 mt-1">Trigger your first build to get started</p>
                <Button onClick={() => setShowBuildModal(true)} className="mt-4">
                  <Play className="h-4 w-4 mr-2" />
                  Trigger Build
                </Button>
              </CardContent>
            </Card>
          ) : (
            <div className="space-y-3">
              {builds.map((build) => (
                <a key={build.id} href={`/builds/${build.id}`} className="block">
                  <Card className="hover:shadow-md transition-shadow">
                    <CardContent className="p-4">
                      <div className="flex items-center justify-between">
                        <div className="flex items-center gap-4">
                          <div>
                            <div className="flex items-center gap-2">
                              <span className="font-mono text-sm font-medium">#{build.number}</span>
                              <Badge variant={getStatusBadge(build.status) as any}>
                                {getStatusLabel(build.status)}
                              </Badge>
                            </div>
                            <p className="text-sm text-gray-500 mt-1 font-mono">{build.commitSha.slice(0, 8)}</p>
                          </div>
                          <div className="hidden sm:block text-sm text-gray-500">
                            <p>{build.commitMsg || 'No message'}</p>
                          </div>
                        </div>
                        <div className="flex items-center gap-4 text-sm text-gray-500">
                          <span>{formatRelativeTime(build.createdAt)}</span>
                          {build.duration && <span>{formatDuration(build.duration)}</span>}
                          <RotateCcw className="h-4 w-4 text-gray-400" />
                        </div>
                      </div>
                    </CardContent>
                  </Card>
                </a>
              ))}
            </div>
          )}
        </div>
      )}

      {activeTab === 'members' && (
        <div className="space-y-6 max-w-3xl">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
            <div>
              <h2 className="text-lg font-semibold">Team Members</h2>
              <p className="text-sm text-gray-500">{members.length} members</p>
            </div>
            <Button onClick={() => setShowInviteModal(true)}>
              <UserPlus className="h-4 w-4 mr-2" />
              Invite Member
            </Button>
          </div>

          {membersLoading ? (
            <Card>
              <CardContent className="py-12 text-center">
                <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-primary-600 mx-auto" />
              </CardContent>
            </Card>
          ) : members.length === 0 ? (
            <Card>
              <CardContent className="py-12 text-center">
                <Users className="h-12 w-12 text-gray-300 mx-auto mb-4" />
                <h3 className="text-lg font-medium text-gray-900">No members yet</h3>
                <p className="text-gray-500 mt-1">Invite team members to collaborate on this project</p>
                <Button onClick={() => setShowInviteModal(true)} className="mt-4">
                  <UserPlus className="h-4 w-4 mr-2" />
                  Invite Member
                </Button>
              </CardContent>
            </Card>
          ) : (
            <Card>
              <CardContent className="p-0">
                <div className="overflow-x-auto">
                  <table className="w-full">
                    <thead>
                      <tr className="border-b border-gray-200 bg-gray-50">
                        <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Member</th>
                        <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Role</th>
                        <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Joined</th>
                        <th className="px-4 py-3 text-right text-xs font-medium text-gray-500 uppercase tracking-wider">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-200">
                      {members.map((member) => (
                        <tr key={member.id} className="hover:bg-gray-50">
                          <td className="px-4 py-4">
                            <div className="flex items-center gap-3">
                              <div className="w-8 h-8 rounded-full bg-primary-100 flex items-center justify-center">
                                <span className="text-sm font-medium text-primary-700">
                                  {member.user.name?.charAt(0) || member.user.email?.charAt(0) || 'U'}
                                </span>
                              </div>
                              <div>
                                <p className="font-medium text-gray-900">{member.user.name || 'Unknown'}</p>
                                <p className="text-sm text-gray-500">{member.user.email}</p>
                              </div>
                            </div>
                          </td>
                          <td className="px-4 py-4">
                            {editingMemberId === member.id ? (
                              <select
                                value={editRole}
                                onChange={(e) => setEditRole(e.target.value as any)}
                                className="text-sm border border-gray-300 rounded-lg px-2 py-1 focus:outline-none focus:ring-2 focus:ring-primary-500"
                              >
                                <option value="OWNER">Owner</option>
                                <option value="ADMIN">Admin</option>
                                <option value="DEVELOPER">Developer</option>
                                <option value="VIEWER">Viewer</option>
                              </select>
                            ) : (
                              <Badge variant={getRoleBadge(member.role) as 'success' | 'warning' | 'error' | 'info' | 'gray'}>
                                {member.role}
                              </Badge>
                            )}
                          </td>
                          <td className="px-4 py-4 text-sm text-gray-500">
                            {new Date(member.joinedAt).toLocaleDateString()}
                          </td>
                          <td className="px-4 py-4 text-right">
                            <div className="flex items-center justify-end gap-2">
                              {editingMemberId === member.id ? (
                                <>
                                  <Button variant="ghost" size="sm" onClick={() => handleUpdateMemberRole(member.id, editRole)}>
                                    Save
                                  </Button>
                                  <Button variant="ghost" size="sm" onClick={() => setEditingMemberId(null)}>
                                    Cancel
                                  </Button>
                                </>
                              ) : (
                                <>
                                  <Button variant="ghost" size="sm" onClick={() => { setEditRole(member.role); setEditingMemberId(member.id); }}>
                                    <Edit2 className="h-4 w-4" />
                                  </Button>
                                  {member.role !== 'OWNER' && (
                                    <Button variant="ghost" size="sm" className="text-red-600 hover:text-red-700 hover:bg-red-50" onClick={() => handleRemoveMember(member.id)}>
                                      <Trash2 className="h-4 w-4" />
                                    </Button>
                                  )}
                                </>
                              )}
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </CardContent>
            </Card>
          )}
        </div>
      )}

      {activeTab === 'settings' && (
        <div className="space-y-6 max-w-2xl">
          <Card>
            <CardHeader>
              <h2 className="text-lg font-semibold">Project Settings</h2>
            </CardHeader>
            <CardContent className="space-y-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Name</label>
                <Input
                  value={currentProject.name}
                  onChange={(e) => {
                    const updated = { ...currentProject, name: e.target.value };
                    updateProject(updated);
                    setCurrentProject(updated);
                  }}
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Slug</label>
                <Input
                  value={currentProject.slug}
                  disabled
                  helperText="Slug cannot be changed"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Description</label>
                <textarea
                  value={currentProject.description || ''}
                  onChange={(e) => {
                    const updated = { ...currentProject, description: e.target.value };
                    updateProject(updated);
                    setCurrentProject(updated);
                  }}
                  rows={3}
                  className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Repository URL</label>
                <Input
                  value={currentProject.repository || ''}
                  onChange={(e) => {
                    const updated = { ...currentProject, repository: e.target.value };
                    updateProject(updated);
                    setCurrentProject(updated);
                  }}
                  type="url"
                  placeholder="https://github.com/user/repo"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Default Branch</label>
                <Input
                  value={currentProject.branch}
                  onChange={(e) => {
                    const updated = { ...currentProject, branch: e.target.value };
                    updateProject(updated);
                    setCurrentProject(updated);
                  }}
                />
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      {showBuildModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50" onClick={() => setShowBuildModal(false)}>
          <Card className="w-full max-w-md max-h-[90vh] overflow-y-auto" onClick={(e) => e.stopPropagation()}>
            <CardHeader>
              <h2 className="text-xl font-semibold">Trigger New Build</h2>
            </CardHeader>
            <form onSubmit={handleTriggerBuild} className="p-6 space-y-4">
              <Input
                label="Branch"
                value={buildForm.branch}
                onChange={(e) => setBuildForm({ ...buildForm, branch: e.target.value })}
                placeholder="main"
              />
              <Input
                label="Commit SHA"
                value={buildForm.commitSha}
                onChange={(e) => setBuildForm({ ...buildForm, commitSha: e.target.value })}
                placeholder="abc1234..."
                required
              />
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Commit Message</label>
                <textarea
                  value={buildForm.commitMsg}
                  onChange={(e) => setBuildForm({ ...buildForm, commitMsg: e.target.value })}
                  rows={3}
                  className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
                  placeholder="Optional commit message"
                />
              </div>
              <div className="flex gap-3 pt-4">
                <Button type="button" variant="secondary" onClick={() => setShowBuildModal(false)} className="flex-1">
                  Cancel
                </Button>
                <Button type="submit" isLoading={isSubmitting} className="flex-1">
                  Trigger Build
                </Button>
              </div>
            </form>
          </Card>
        </div>
      )}

      {showInviteModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50" onClick={() => setShowInviteModal(false)}>
          <Card className="w-full max-w-md" onClick={(e) => e.stopPropagation()}>
            <CardHeader>
              <h2 className="text-xl font-semibold">Invite Team Member</h2>
            </CardHeader>
            <form onSubmit={handleInviteMember} className="p-6 space-y-4">
              <Input
                label="Email Address"
                type="email"
                value={inviteForm.email}
                onChange={(e) => setInviteForm({ ...inviteForm, email: e.target.value })}
                placeholder="member@example.com"
                required
                autoFocus
              />
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Role</label>
                <select
                  value={inviteForm.role}
                  onChange={(e) => setInviteForm({ ...inviteForm, role: e.target.value })}
                  className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
                >
                  <option value="VIEWER">Viewer (read-only)</option>
                  <option value="DEVELOPER">Developer (can trigger builds)</option>
                  <option value="ADMIN">Admin (manage project & members)</option>
                  <option value="OWNER">Owner (full control)</option>
                </select>
              </div>
              <div className="flex gap-3 pt-4">
                <Button type="button" variant="secondary" onClick={() => setShowInviteModal(false)} className="flex-1">
                  Cancel
                </Button>
                <Button type="submit" isLoading={inviteSubmitting} className="flex-1">
                  Send Invite
                </Button>
              </div>
            </form>
          </Card>
        </div>
      )}
    </div>
  );
}