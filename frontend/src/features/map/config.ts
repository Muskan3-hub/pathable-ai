import type { ReportCategory } from '../reports/types';
import type { MapBounds } from './types';

// India-wide default view.
export const MAP_DEFAULT_CENTER: [number, number] = [22.9734, 78.6569];
export const MAP_DEFAULT_ZOOM = 5;
export const MAP_MIN_ZOOM = 4;
export const MAP_MAX_ZOOM = 19;

export const INDIA_BOUNDS: MapBounds = {
  min_lon: 68.0,
  min_lat: 6.5,
  max_lon: 97.5,
  max_lat: 37.5,
};

// Tile provider is configurable. The default is the public OpenStreetMap
// tile server for local development only. Production deployments must set
// VITE_MAP_TILE_URL and VITE_MAP_TILE_ATTRIBUTION to a provider that allows
// their traffic. See docs/phase5-interactive-map.md.
export const MAP_TILE_URL =
  (import.meta.env.VITE_MAP_TILE_URL as string | undefined)?.trim() ||
  'https://tile.openstreetmap.org/{z}/{x}/{y}.png';

export const MAP_TILE_ATTRIBUTION =
  (import.meta.env.VITE_MAP_TILE_ATTRIBUTION as string | undefined)?.trim() ||
  '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';

function parseMaxZoom(value: unknown): number {
  const parsed = Number(value);
  if (!Number.isFinite(parsed) || parsed < MAP_MIN_ZOOM || parsed > 22) {
    return MAP_MAX_ZOOM;
  }
  return Math.round(parsed);
}

export const MAP_TILE_MAX_ZOOM = parseMaxZoom(
  import.meta.env.VITE_MAP_TILE_MAX_ZOOM,
);

export const RADIUS_OPTIONS: { value: number; label: string }[] = [
  { value: 250, label: '250 m' },
  { value: 500, label: '500 m' },
  { value: 1000, label: '1 km' },
  { value: 2000, label: '2 km' },
  { value: 5000, label: '5 km' },
];

export const MAP_PAGE_SIZE = 200;
export const NEARBY_PAGE_SIZE = 10;

const CATEGORY_ORDER = [
  'Potholes',
  'Damaged Footpaths',
  'Uneven Walking Surfaces',
  'Parked Vehicles Blocking Footpaths',
  'Construction Barriers',
  'Blocked Pedestrian Pathways',
  'Missing or Inaccessible Wheelchair Ramps',
  'Other Pedestrian Obstructions',
];

const CATEGORY_SHORT_LABELS: Record<string, string> = {
  Potholes: 'Potholes',
  'Damaged Footpaths': 'Damaged footpaths',
  'Uneven Walking Surfaces': 'Uneven surfaces',
  'Parked Vehicles Blocking Footpaths': 'Parked vehicles',
  'Construction Barriers': 'Construction barriers',
  'Blocked Pedestrian Pathways': 'Blocked pedestrian pathways',
  'Missing or Inaccessible Wheelchair Ramps':
    'Missing/inaccessible ramps',
  'Other Pedestrian Obstructions': 'Other obstacles',
};

export function categoryFilterLabel(name: string): string {
  return CATEGORY_SHORT_LABELS[name] ?? name;
}

export function orderCategories(
  categories: ReportCategory[],
): ReportCategory[] {
  const rank = new Map(CATEGORY_ORDER.map((name, index) => [name, index]));
  return [...categories].sort((first, second) => {
    const firstRank = rank.get(first.name);
    const secondRank = rank.get(second.name);
    if (firstRank !== undefined && secondRank !== undefined) {
      return firstRank - secondRank;
    }
    if (firstRank !== undefined) return -1;
    if (secondRank !== undefined) return 1;
    return first.name.localeCompare(second.name);
  });
}
