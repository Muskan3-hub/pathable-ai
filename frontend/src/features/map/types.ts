import type {
  ReportCategory,
  Severity,
  VerificationStatus,
} from '../reports/types';

export type MapBounds = {
  min_lon: number;
  min_lat: number;
  max_lon: number;
  max_lat: number;
};

export type MapObstruction = {
  id: string;
  category: ReportCategory;
  description: string;
  latitude: number;
  longitude: number;
  severity: Severity;
  verification_status: VerificationStatus;
  is_active: boolean;
  has_image: boolean;
  created_at: string;
  expires_at: string | null;
};

export type NearbyObstruction = MapObstruction & {
  distance_m: number;
};

export type MapObstructionList = {
  items: MapObstruction[];
  page: number;
  page_size: number;
  total: number;
  pages: number;
};

export type NearbyObstructionList = {
  items: NearbyObstruction[];
  page: number;
  page_size: number;
  total: number;
  pages: number;
  radius_m: number;
  latitude: number;
  longitude: number;
};

export type MapObstructionParams = MapBounds & {
  category_id?: string;
  severity?: Severity;
  status?: VerificationStatus;
  active_only?: boolean;
  page?: number;
  page_size?: number;
};

export type NearbyObstructionParams = {
  latitude: number;
  longitude: number;
  radius_m: number;
  category_id?: string;
  severity?: Severity;
  status?: VerificationStatus;
  active_only?: boolean;
  page?: number;
  page_size?: number;
};

export type GeocodeBoundingBox = {
  south: number;
  north: number;
  west: number;
  east: number;
};

export type GeocodeResult = {
  place_id: number | null;
  display_name: string;
  latitude: number;
  longitude: number;
  result_type: string | null;
  importance: number | null;
  bounding_box: GeocodeBoundingBox | null;
};

export type GeocodeSearchResponse = {
  query: string;
  results: GeocodeResult[];
};
