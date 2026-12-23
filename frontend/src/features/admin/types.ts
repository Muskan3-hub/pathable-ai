export type OverviewResponse = {
  users: { total: number; active: number };
  reports: {
    total: number;
    verified: number;
    pending: number;
    rejected: number;
    expired: number;
    last_30_days: number;
  };
  reports_by_category: { category: string; count: number }[];
  reports_by_severity: { severity: string; count: number }[];
  ai: { analyses: number };
  community: { verifications: number; votes: number };
  routes: { total: number };
  notifications: { total: number; unread: number };
};

export type AdminUser = {
  id: string;
  full_name: string;
  email: string;
  role: string;
  is_active: boolean;
  created_at: string;
  report_count: number;
  verification_count: number;
};

export type AdminUserListResponse = {
  items: AdminUser[];
  total: number;
  offset: number;
  limit: number;
};