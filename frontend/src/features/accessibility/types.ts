export type AccessibilityFactor = {
  key: string;
  label: string;
  impact: number;
  detail: string;
};

export type KnownObstacle = {
  id: string;
  category: string;
  severity: string;
  status: string;
  distance_m: number | null;
  created_at: string;
  credibility: number | null;
};

export type AccessibilityAssessment = {
  latitude: number;
  longitude: number;
  radius_m: number;
  accessibility_score: number | null;
  confidence_score: number;
  classification: string;
  confidence_classification: string;
  factors: AccessibilityFactor[];
  verified_obstruction_count: number;
  pending_obstruction_count: number;
  total_obstruction_count: number;
  supporting_reports: number;
  known_obstacles: KnownObstacle[];
  unknown_factors: string[];
  infrastructure: Record<string, unknown> | null;
  data_sources: string[];
  last_updated: string | null;
  evidence_count: number;
  missing_information: string[];
  explanation: string;
  counts_by_category: Record<string, number>;
  counts_by_severity: Record<string, number>;
  counts_by_status: Record<string, number>;
  bbox?: Record<string, number>;
  area_report_count?: number;
};
