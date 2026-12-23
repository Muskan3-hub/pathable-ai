export type MobilityProfile =
  | 'general'
  | 'wheelchair'
  | 'elderly'
  | 'mobility_difficulty';

export type OptimizationPreference = 'fastest' | 'shortest' | 'accessible' | 'balanced';

export interface RoutePlanRequest {
  origin_latitude: number;
  origin_longitude: number;
  destination_latitude: number;
  destination_longitude: number;
  mobility_profile: string;
  optimization: string;
  preferences: RoutePreferences;
}

export interface RoutePreferences {
  avoid_stairs: boolean;
  prefer_ramps: boolean;
  avoid_steep_inclines: boolean;
  prefer_smooth_surfaces: boolean;
  avoid_known_obstructions: boolean;
  max_walking_distance_m?: number | null;
}

export interface RouteSegment {
  sequence: number;
  from_node: string;
  to_node: string;
  distance_m: number;
  duration_seconds: number;
  geometry: number[][];
  highway?: string | null;
  surface?: string | null;
  smoothness?: string | null;
  width_m?: number | null;
  incline?: string | null;
  has_stairs: boolean;
  has_ramp: boolean;
  wheelchair_accessible?: boolean | null;
  obstruction_penalty: number;
  cost: number;
}

export interface RouteAlternative {
  label: string;
  optimization: string;
  distance_m: number;
  duration_seconds: number;
  accessibility_score: number | null;
  confidence_score: number | null;
  classification: string | null;
  geometry: { type: string; coordinates: number[][] };
  segments: RouteSegment[];
  known_obstacles: { id: string; category: string; severity: string; status: string }[];
  unknown_factors: string[];
  warnings: string[];
  explanation: string;
}

export interface RoutePlanResponse {
  route_id: string | null;
  status: string;
  origin: { latitude: number; longitude: number };
  destination: { latitude: number; longitude: number };
  mobility_profile: string;
  optimization: string;
  data_source: string;
  retrieved_at: string | null;
  distance_m: number;
  duration_seconds: number;
  accessibility_score: number | null;
  confidence_score: number | null;
  classification: string | null;
  geometry: { type: string; coordinates: number[][] };
  segments: RouteSegment[];
  alternatives: RouteAlternative[];
  known_obstacles: { id: string; category: string; severity: string; status: string }[];
  unknown_factors: string[];
  warnings: string[];
  explanation: string;
}

export interface RouteHistoryItem {
  route_id: string;
  origin: { latitude: number; longitude: number };
  destination: { latitude: number; longitude: number };
  mobility_profile: string;
  distance_m: number | null;
  duration_seconds: number | null;
  accessibility_score: number | null;
  status: string;
  created_at: string;
}

export interface NetworkStatus {
  available: boolean;
  provider: string;
  data_source: string;
  node_count: number;
  edge_count: number;
  cached_regions: number;
  last_updated: string | null;
  error: string | null;
}