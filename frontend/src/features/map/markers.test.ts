import { describe, expect, it, vi } from 'vitest';
import { buildMarkerIcon, formatDistance, SEVERITY_COLORS } from './markers';

vi.mock('leaflet', () => ({
  divIcon: (options: unknown) => options,
}));

type IconOptions = { html: string };

function htmlOf(icon: unknown): string {
  return (icon as IconOptions).html;
}

describe('map markers', () => {
  it('uses a different colour for each severity', () => {
    const low = htmlOf(buildMarkerIcon('low', 'pending'));
    const medium = htmlOf(buildMarkerIcon('medium', 'pending'));
    const high = htmlOf(buildMarkerIcon('high', 'pending'));
    const critical = htmlOf(buildMarkerIcon('critical', 'pending'));

    expect(low).toContain(SEVERITY_COLORS.low);
    expect(medium).toContain(SEVERITY_COLORS.medium);
    expect(high).toContain(SEVERITY_COLORS.high);
    expect(critical).toContain(SEVERITY_COLORS.critical);
    expect(new Set([low, medium, high, critical]).size).toBe(4);
  });

  it('distinguishes pending, verified, rejected and expired markers', () => {
    const pending = htmlOf(buildMarkerIcon('high', 'pending'));
    const verified = htmlOf(buildMarkerIcon('high', 'verified'));
    const rejected = htmlOf(buildMarkerIcon('high', 'rejected'));
    const expired = htmlOf(buildMarkerIcon('high', 'expired'));

    expect(pending).toContain('<circle cx="15" cy="14.3" r="3.1"');
    expect(verified).toContain('M10.2 14.6l2.6 2.6');
    expect(verified).toContain('stroke="#0f172a"');
    expect(rejected).toContain('#64748b');
    expect(rejected).toContain('M11.3 10.6l7.4 7.4');
    expect(expired).toContain('#64748b');
    expect(expired).toContain('M10.8 14.3h8.4');
    expect(new Set([pending, verified, rejected, expired]).size).toBe(4);
  });

  it('formats distances in metres and kilometres', () => {
    expect(formatDistance(120.4)).toBe('120 m');
    expect(formatDistance(999)).toBe('999 m');
    expect(formatDistance(1000)).toBe('1.0 km');
    expect(formatDistance(2450)).toBe('2.5 km');
  });
});
