import { formatDistanceToNow, format } from 'date-fns';

export function formatRelativeTime(date: string | Date): string {
  return formatDistanceToNow(new Date(date), { addSuffix: true });
}

export function formatDateTime(date: string | Date): string {
  return format(new Date(date), 'MMM d, yyyy HH:mm');
}

export function formatDate(date: string | Date): string {
  return format(new Date(date), 'MMM d, yyyy');
}

export function formatTime(date: string | Date): string {
  return format(new Date(date), 'HH:mm:ss');
}

export function formatDuration(seconds: number | null): string {
  if (seconds === null || seconds === undefined) return '—';
  if (seconds < 60) return `${seconds}s`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ${seconds % 60}s`;
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  return `${hours}h ${minutes}m`;
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(1)} GB`;
}

export function getStatusBadge(status: string): string {
  switch (status) {
    case 'SUCCESS': return 'badge-success';
    case 'FAILED': return 'badge-error';
    case 'RUNNING': return 'badge-info';
    case 'QUEUED': return 'badge-warning';
    case 'PENDING': return 'badge-gray';
    case 'CANCELLED': return 'badge-gray';
    case 'ONLINE': return 'badge-success';
    case 'OFFLINE': return 'badge-gray';
    case 'BUSY': return 'badge-warning';
    case 'MAINTENANCE': return 'badge-info';
    default: return 'badge-gray';
  }
}

export function getStatusLabel(status: string): string {
  switch (status) {
    case 'SUCCESS': return 'Success';
    case 'FAILED': return 'Failed';
    case 'RUNNING': return 'Running';
    case 'QUEUED': return 'Queued';
    case 'PENDING': return 'Pending';
    case 'CANCELLED': return 'Cancelled';
    case 'ONLINE': return 'Online';
    case 'OFFLINE': return 'Offline';
    case 'BUSY': return 'Busy';
    case 'MAINTENANCE': return 'Maintenance';
    default: return status;
  }
}

export function getArtifactTypeLabel(type: string): string {
  const labels: Record<string, string> = {
    APK: 'Android APK',
    AAB: 'Android App Bundle',
    IPA: 'iOS IPA',
    ZIP: 'ZIP Archive',
    TAR_GZ: 'Tarball',
    OTHER: 'Other',
  };
  return labels[type] || type;
}

export function getRoleBadge(role: string): string {
  switch (role) {
    case 'OWNER': return 'badge-info';
    case 'ADMIN': return 'badge-warning';
    case 'DEVELOPER': return 'badge-success';
    case 'VIEWER': return 'badge-gray';
    default: return 'badge-gray';
  }
}