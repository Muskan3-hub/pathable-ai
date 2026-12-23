export interface NotificationItem {
  id: string;
  user_id: string;
  category: string;
  title: string;
  description: string;
  report_id: string | null;
  route_plan_id: string | null;
  latitude: number | null;
  longitude: number | null;
  is_read: boolean;
  created_at: string;
  read_at: string | null;
}

export interface NotificationListResponse {
  items: NotificationItem[];
  total: number;
  unread_count: number;
}

export interface UnreadCountResponse {
  unread_count: number;
}

export interface NotificationPreferences {
  nearby_obstruction_alerts: boolean;
  high_severity_alerts: boolean;
  route_change_alerts: boolean;
  verification_updates: boolean;
  notification_radius_m: number;
  mobility_profile_relevance: boolean;
}