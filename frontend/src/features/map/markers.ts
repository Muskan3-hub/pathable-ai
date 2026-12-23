import { divIcon, type DivIcon } from 'leaflet';
import type { Severity, VerificationStatus } from '../reports/types';

export const SEVERITY_COLORS: Record<Severity, string> = {
  low: '#0284c7',
  medium: '#d97706',
  high: '#ea580c',
  critical: '#dc2626',
};

export const INACTIVE_COLOR = '#64748b';

const iconCache = new Map<string, DivIcon>();

function statusMark(status: VerificationStatus): string {
  switch (status) {
    case 'verified':
      return '<path d="M10.2 14.6l2.6 2.6 5.4-5.6" fill="none" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>';
    case 'rejected':
      return '<path d="M11.3 10.6l7.4 7.4M18.7 10.6l-7.4 7.4" fill="none" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round"/>';
    case 'expired':
      return '<path d="M10.8 14.3h8.4" fill="none" stroke="#ffffff" stroke-width="2.4" stroke-linecap="round"/>';
    default:
      return '<circle cx="15" cy="14.3" r="3.1" fill="#ffffff"/>';
  }
}

export function buildMarkerIcon(
  severity: Severity,
  status: VerificationStatus,
): DivIcon {
  const key = `${severity}:${status}`;
  const cached = iconCache.get(key);
  if (cached) {
    return cached;
  }

  const inactive = status === 'rejected' || status === 'expired';
  const fill = inactive ? INACTIVE_COLOR : SEVERITY_COLORS[severity];
  const stroke =
    status === 'verified'
      ? '#0f172a'
      : inactive
        ? '#475569'
        : '#ffffff';
  const strokeWidth = status === 'verified' ? 2.4 : 2;
  const dash = inactive ? ' stroke-dasharray="3 2"' : '';
  const opacity = inactive ? '0.8' : '1';

  const html = `
    <div style="width:30px;height:40px;opacity:${opacity}">
      <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 30 40" width="30" height="40" aria-hidden="true" focusable="false">
        <path d="M15 1.5C7.9 1.5 2.2 7.2 2.2 14.2c0 9.4 10.9 22.4 12.1 23.8.4.5 1 .5 1.4 0 1.2-1.4 12.1-14.4 12.1-23.8C27.8 7.2 22.1 1.5 15 1.5z" fill="${fill}" stroke="${stroke}" stroke-width="${strokeWidth}"${dash}/>
        ${statusMark(status)}
      </svg>
    </div>`;

  const icon = divIcon({
    className: 'pathable-marker',
    html,
    iconSize: [30, 40],
    iconAnchor: [15, 39],
    popupAnchor: [0, -34],
  });
  iconCache.set(key, icon);
  return icon;
}

let userIcon: DivIcon | null = null;

export function userLocationIcon(): DivIcon {
  if (userIcon) {
    return userIcon;
  }
  userIcon = divIcon({
    className: 'pathable-user-marker',
    html: `
      <div style="width:20px;height:20px;border-radius:9999px;background:#0284c7;border:3px solid #ffffff;box-shadow:0 0 0 2px rgba(2,132,199,0.35)"></div>`,
    iconSize: [20, 20],
    iconAnchor: [10, 10],
  });
  return userIcon;
}

let selectedIcon: DivIcon | null = null;

export function selectedPointIcon(): DivIcon {
  if (selectedIcon) {
    return selectedIcon;
  }
  selectedIcon = divIcon({
    className: 'pathable-selected-marker',
    html: `
      <div style="width:28px;height:40px">
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 30 40" width="28" height="40" aria-hidden="true" focusable="false">
          <path d="M15 1.5C7.9 1.5 2.2 7.2 2.2 14.2c0 9.4 10.9 22.4 12.1 23.8.4.5 1 .5 1.4 0 1.2-1.4 12.1-14.4 12.1-23.8C27.8 7.2 22.1 1.5 15 1.5z" fill="#0f172a" stroke="#ffffff" stroke-width="2.2"/>
          <circle cx="15" cy="14" r="4.6" fill="none" stroke="#ffffff" stroke-width="2"/>
        </svg>
      </div>`,
    iconSize: [28, 40],
    iconAnchor: [14, 39],
  });
  return selectedIcon;
}

export function formatDistance(distanceM: number): string {
  if (!Number.isFinite(distanceM)) {
    return '';
  }
  if (distanceM < 1000) {
    return `${Math.round(distanceM)} m`;
  }
  return `${(distanceM / 1000).toFixed(1)} km`;
}
