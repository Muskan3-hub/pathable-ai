export type Severity = 'low' | 'medium' | 'high' | 'critical';

export type VerificationStatus = 'pending' | 'verified' | 'rejected' | 'expired';

export type VerificationAction = 'confirmed' | 'removed' | 'incorrect';

export type VoteValue = 'upvote' | 'downvote';

export type ReportCategory = {
  id: string;
  name: string;
  description: string | null;
};

export type DetectionBbox = {
  x: number;
  y: number;
  width: number;
  height: number;
};

export type Detection = {
  id: string;
  raw_label: string;
  obstruction_class: string;
  obstruction_class_label: string;
  confidence: number;
  bbox: DetectionBbox;
};

export type ImageAnalysis = {
  id: string;
  model_name: string;
  model_version: string;
  model_license: string;
  model_source: string;
  weights_sha256: string | null;
  confidence_threshold: number;
  image_width: number;
  image_height: number;
  inference_ms: number;
  detection_count: number;
  detections: Detection[];
  created_at: string;
  updated_at: string;
};

export type ReportImage = {
  id: string;
  url: string;
  uploaded_at: string;
  analysis: ImageAnalysis | null;
};

export type AiModelInfo = {
  name: string;
  version: string;
  license: string;
  source: string;
  weights_file: string;
  weights_sha256: string | null;
  confidence_threshold: number;
  image_size: number;
};

export type AiClassSupport = 'supported' | 'requires_training' | 'not_supported';

export type AiClassInfo = {
  key: string;
  label: string;
  description: string;
  status: AiClassSupport;
  note: string;
  model_labels: string[];
};

export type AiCapabilities = {
  available: boolean;
  unavailable_reason: string | null;
  model: AiModelInfo;
  classes: AiClassInfo[];
};

export type Reporter = {
  id: string;
  full_name: string;
};

export type CredibilityFactor = {
  key: string;
  label: string;
  impact: number;
  detail: string;
};

export type CredibilityScore = {
  score: number;
  band: 'low' | 'medium' | 'high';
  factors: CredibilityFactor[];
  disclaimer: string;
};

export type ViewerState = {
  has_active_verification: boolean;
  verification_action: string | null;
  vote: VoteValue | null;
  is_reporter: boolean;
};

export type StatusExplanation = {
  status: VerificationStatus;
  headline: string;
  reason: string;
};

export type TrustSummary = {
  confirmation_count: number;
  rejection_count: number;
  removed_count: number;
  incorrect_count: number;
  active_verification_count: number;
  distinct_verifiers: number;
  upvote_count: number;
  downvote_count: number;
  credibility: CredibilityScore;
  status_explanation: StatusExplanation;
  viewer: ViewerState | null;
};

export type VerificationHistoryItem = {
  id: string;
  verifier: Reporter;
  action: string;
  comment: string | null;
  latitude: number | null;
  longitude: number | null;
  active: boolean;
  created_at: string;
  superseded_at: string | null;
};

export type VerificationSubmitPayload = {
  action: VerificationAction;
  comment?: string;
  latitude?: number;
  longitude?: number;
  reactivate?: boolean;
};

export type VoteSummary = {
  report_id: string;
  upvote_count: number;
  downvote_count: number;
  score: number;
  viewer_vote: VoteValue | null;
};

export type DuplicateReportItem = {
  id: string;
  category: ReportCategory;
  description: string;
  latitude: number;
  longitude: number;
  severity: Severity;
  verification_status: VerificationStatus;
  created_at: string;
  expires_at: string | null;
  distance_m: number;
  age_hours: number;
};

export type DuplicateReportList = {
  category_id: string;
  latitude: number;
  longitude: number;
  radius_m: number;
  time_window_hours: number;
  items: DuplicateReportItem[];
};

export type Report = {
  id: string;
  category: ReportCategory;
  description: string;
  latitude: number;
  longitude: number;
  severity: Severity;
  verification_status: VerificationStatus;
  is_active: boolean;
  reporter: Reporter;
  images: ReportImage[];
  created_at: string;
  updated_at: string;
  expires_at: string | null;
  trust?: TrustSummary | null;
};

export type PaginatedReports = {
  items: Report[];
  page: number;
  page_size: number;
  total: number;
  pages: number;
};

export type ReportListParams = {
  page?: number;
  page_size?: number;
  category_id?: string;
  severity?: Severity;
  status?: VerificationStatus;
  active_only?: boolean;
  min_lon?: number;
  min_lat?: number;
  max_lon?: number;
  max_lat?: number;
};

export type ReportCreatePayload = {
  category_id: string;
  description: string;
  latitude: number;
  longitude: number;
  severity: Severity;
};

export type ReportUpdatePayload = Partial<ReportCreatePayload>;
