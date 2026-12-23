import { apiClient } from '../../lib/api/client';
import type { OverviewResponse, AdminUserListResponse, AdminUser } from './types';

export type ReportsAnalytics = {
  days: number;
  daily: { date: string; count: number }[];
  high_severity_locations: { latitude: number; longitude: number; count: number }[];
};
export type UsersAnalytics = { by_role: { role: string; count: number }[]; top_reporters: { user_id: string; full_name: string; report_count: number }[] };
export type AIAnalytics = {
  images: number;
  analyses: number;
  images_without_analysis: number;
  detections: number;
  by_obstruction_class: { obstruction_class: string; count: number }[];
  by_raw_label: { raw_label: string; count: number }[];
  model_note: string;
};
export type AccessibilityAnalytics = { report_categories: { category: string; count: number }[]; note: string };
export type RoutingAnalytics = {
  total: number;
  successful: number;
  failed: number;
  by_profile: { profile: string; count: number }[];
  by_optimization: { optimization: string; count: number }[];
  common_failures: { error: string | null; count: number }[];
};
export type CommunityAnalytics = {
  verifications: number;
  verifications_by_result: { result: string; count: number }[];
  votes: number;
  votes_by_type: { vote_type: string; count: number }[];
};
export type AdminReportSummary = {
  id: string;
  category: { name: string };
  description: string;
  severity: string;
  verification_status: string;
  flagged_for_review: boolean;
  created_at: string;
};
export type AdminReportListResponse = { items: AdminReportSummary[]; total: number };

export async function fetchOverview(): Promise<OverviewResponse> {
  const { data } = await apiClient.get('/api/v1/admin/analytics/overview');
  return data;
}

export async function fetchAdminUsers(params: {
  q?: string;
  role?: string;
  is_active?: boolean;
  offset?: number;
  limit?: number;
}): Promise<AdminUserListResponse> {
  const { data } = await apiClient.get('/api/v1/admin/users', { params });
  return data;
}

export async function updateUserRole(id: string, role: string): Promise<AdminUser> {
  const { data } = await apiClient.patch(`/api/v1/admin/users/${id}/role`, { role });
  return data;
}

export async function updateUserStatus(id: string, is_active: boolean): Promise<AdminUser> {
  const { data } = await apiClient.patch(`/api/v1/admin/users/${id}/status`, { is_active });
  return data;
}
export async function fetchReportsAnalytics(days = 30): Promise<ReportsAnalytics> {
  const { data } = await apiClient.get('/api/v1/admin/analytics/reports', { params: { days } });
  return data;
}
export async function fetchUsersAnalytics(): Promise<UsersAnalytics> {
  const { data } = await apiClient.get('/api/v1/admin/analytics/users');
  return data;
}
export async function fetchAIAnalytics(): Promise<AIAnalytics> {
  const { data } = await apiClient.get('/api/v1/admin/analytics/ai');
  return data;
}
export async function fetchAccessibilityAnalytics(): Promise<AccessibilityAnalytics> {
  const { data } = await apiClient.get('/api/v1/admin/analytics/accessibility');
  return data;
}
export async function fetchRoutingAnalytics(): Promise<RoutingAnalytics> {
  const { data } = await apiClient.get('/api/v1/admin/analytics/routing');
  return data;
}
export async function fetchCommunityAnalytics(): Promise<CommunityAnalytics> {
  const { data } = await apiClient.get('/api/v1/admin/analytics/community');
  return data;
}
export async function fetchAdminReports(): Promise<AdminReportListResponse> {
  const { data } = await apiClient.get('/api/v1/admin/reports');
  return data;
}
