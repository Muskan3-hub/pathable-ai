import type { Severity, VerificationStatus } from './types';

export const SEVERITIES: { value: Severity; label: string }[] = [
  { value: 'low', label: 'Low' },
  { value: 'medium', label: 'Medium' },
  { value: 'high', label: 'High' },
  { value: 'critical', label: 'Critical' },
];

export const STATUS_OPTIONS: { value: VerificationStatus; label: string }[] = [
  { value: 'pending', label: 'Pending' },
  { value: 'verified', label: 'Verified' },
  { value: 'rejected', label: 'Rejected' },
  { value: 'expired', label: 'Expired' },
];

const severityLabels: Record<Severity, string> = {
  low: 'Low',
  medium: 'Medium',
  high: 'High',
  critical: 'Critical',
};

const severityClasses: Record<Severity, string> = {
  low: 'bg-sky-50 text-sky-700 ring-sky-600/20',
  medium: 'bg-amber-50 text-amber-800 ring-amber-600/20',
  high: 'bg-orange-50 text-orange-800 ring-orange-600/20',
  critical: 'bg-red-50 text-red-700 ring-red-600/20',
};

const statusLabels: Record<VerificationStatus, string> = {
  pending: 'Pending',
  verified: 'Verified',
  rejected: 'Rejected',
  expired: 'Expired',
};

const statusClasses: Record<VerificationStatus, string> = {
  pending: 'bg-slate-100 text-slate-700 ring-slate-500/20',
  verified: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20',
  rejected: 'bg-red-50 text-red-700 ring-red-600/20',
  expired: 'bg-amber-50 text-amber-800 ring-amber-600/20',
};

export function severityLabel(severity: Severity): string {
  return severityLabels[severity] ?? severity;
}

export function severityClass(severity: Severity): string {
  return severityClasses[severity] ?? severityClasses.low;
}

export function statusLabel(status: VerificationStatus): string {
  return statusLabels[status] ?? status;
}

export function statusClass(status: VerificationStatus): string {
  return statusClasses[status] ?? statusClasses.pending;
}

export function formatDateTime(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return date.toLocaleString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function formatAge(createdAt: string, now: number = Date.now()): string {
  const created = new Date(createdAt).getTime();
  if (Number.isNaN(created)) {
    return 'Unknown age';
  }
  const diffMs = Math.max(0, now - created);
  const minutes = Math.floor(diffMs / 60_000);
  if (minutes < 60) {
    return minutes < 1 ? 'Less than 1 minute old' : `${minutes} minute${minutes === 1 ? '' : 's'} old`;
  }
  const hours = Math.floor(minutes / 60);
  if (hours < 24) {
    return `${hours} hour${hours === 1 ? '' : 's'} old`;
  }
  const days = Math.floor(hours / 24);
  return `${days} day${days === 1 ? '' : 's'} old`;
}

export function verificationActionLabel(action: string): string {
  switch (action) {
    case 'confirmed':
      return 'Confirmed obstruction';
    case 'removed':
      return 'Reported removed';
    case 'incorrect':
      return 'Reported incorrect';
    case 'rejected':
      return 'Rejected';
    default:
      return action;
  }
}

export function voteValueLabel(vote: 'upvote' | 'downvote'): string {
  return vote === 'upvote' ? 'Upvote' : 'Downvote';
}

export const SEVERITY_VALUES = SEVERITIES.map((item) => item.value);
export const STATUS_VALUES = STATUS_OPTIONS.map((item) => item.value);

export function formatConfidence(value: number): string {
  const clamped = Math.max(0, Math.min(1, value));
  return `${Math.round(clamped * 100)}%`;
}

export function detectionBoxClasses(obstructionClass: string): string {
  switch (obstructionClass) {
    case 'vehicles_blocking_footpaths':
      return 'border-amber-400 bg-amber-300/15';
    case 'other_detectable_obstacles':
      return 'border-sky-400 bg-sky-300/15';
    default:
      return 'border-red-400 bg-red-300/15';
  }
}

export const MAX_IMAGES = 6;
export const MAX_IMAGE_BYTES = 5 * 1024 * 1024;
export const ALLOWED_IMAGE_TYPES = ['image/jpeg', 'image/png', 'image/webp'];
