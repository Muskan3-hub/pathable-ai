import { useQuery } from '@tanstack/react-query';
import { useAuth } from '../auth/AuthContext';
import { fetchMyReports } from '../reports/api';
import { fetchRouteHistory } from '../routes/api';
import { fetchUnreadCount } from '../notifications/api';
import type { VerificationStatus } from '../reports/types';

function formatDate(value: string | null | undefined): string {
  if (!value) return 'None yet';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return 'None yet';
  return date.toLocaleDateString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  });
}

function StatCard({ label, value, loading }: { label: string; value: number; loading: boolean }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <p className="text-xs font-medium text-slate-500">{label}</p>
      <p className="mt-2 text-2xl font-semibold text-slate-900">
        {loading ? '—' : value}
      </p>
    </div>
  );
}

export function DashboardPage() {
  const { user } = useAuth();

  const reportsTotalQuery = useQuery({
    queryKey: ['dashboard', 'reports', 'mine', 'all'],
    queryFn: () => fetchMyReports({ page: 1, page_size: 1 }),
    staleTime: 60_000,
  });

  const verifiedQuery = useQuery({
    queryKey: ['dashboard', 'reports', 'mine', 'verified'],
    queryFn: () =>
      fetchMyReports({ page: 1, page_size: 1, status: 'verified' as VerificationStatus }),
    staleTime: 60_000,
  });

  const pendingQuery = useQuery({
    queryKey: ['dashboard', 'reports', 'mine', 'pending'],
    queryFn: () =>
      fetchMyReports({ page: 1, page_size: 1, status: 'pending' as VerificationStatus }),
    staleTime: 60_000,
  });

  const routeHistoryQuery = useQuery({
    queryKey: ['dashboard', 'routes', 'history'],
    queryFn: fetchRouteHistory,
    staleTime: 60_000,
  });

  const unreadQuery = useQuery({
    queryKey: ['dashboard', 'notifications', 'unread'],
    queryFn: fetchUnreadCount,
    staleTime: 60_000,
  });

  const statsLoading =
    reportsTotalQuery.isPending ||
    verifiedQuery.isPending ||
    pendingQuery.isPending ||
    routeHistoryQuery.isPending ||
    unreadQuery.isPending;

  const reportsTotal = reportsTotalQuery.data?.total ?? 0;
  const verifiedTotal = verifiedQuery.data?.total ?? 0;
  const pendingTotal = pendingQuery.data?.total ?? 0;
  const routePlans = routeHistoryQuery.data?.length ?? 0;
  const unreadNotifications = unreadQuery.data?.unread_count ?? 0;

  const lastReport = reportsTotalQuery.data?.items?.[0];
  const lastRoute = routeHistoryQuery.data?.[0];

  const memberSince = user
    ? new Date(user.created_at).toLocaleDateString(undefined, {
        year: 'numeric',
        month: 'long',
        day: 'numeric',
      })
    : '—';

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
          Dashboard
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Welcome back, {user?.full_name ?? 'there'}.
        </p>
      </div>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-slate-900">
          About PathAble AI
        </h2>
        <p className="mt-2 text-sm text-slate-600">
          PathAble AI improves pedestrian accessibility by combining
          crowdsourced obstruction reports, accessibility intelligence, and
          accessible route planning. Community members report barriers on
          footpaths, the platform tracks their verification and status, and
          route planning avoids known obstacles for different mobility profiles.
        </p>
      </section>

      <section>
        <h2 className="mb-3 text-sm font-semibold text-slate-900">
          Your activity
        </h2>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <StatCard
            label="Reports submitted"
            value={reportsTotal}
            loading={statsLoading}
          />
          <StatCard
            label="Verified reports"
            value={verifiedTotal}
            loading={statsLoading}
          />
          <StatCard
            label="Pending reports"
            value={pendingTotal}
            loading={statsLoading}
          />
          <StatCard
            label="Route plans saved"
            value={routePlans}
            loading={statsLoading}
          />
          <StatCard
            label="Unread notifications"
            value={unreadNotifications}
            loading={statsLoading}
          />
        </div>
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-slate-900">
          Recent activity
        </h2>
        <dl className="mt-3 grid gap-3 sm:grid-cols-3">
          <div>
            <dt className="text-xs font-medium text-slate-500">
              Last report submitted
            </dt>
            <dd className="mt-1 text-sm text-slate-900">
              {reportsTotalQuery.isPending
                ? 'Loading…'
                : formatDate(lastReport?.created_at)}
            </dd>
          </div>
          <div>
            <dt className="text-xs font-medium text-slate-500">
              Last route planned
            </dt>
            <dd className="mt-1 text-sm text-slate-900">
              {routeHistoryQuery.isPending
                ? 'Loading…'
                : formatDate(lastRoute?.created_at)}
            </dd>
          </div>
          <div>
            <dt className="text-xs font-medium text-slate-500">Member since</dt>
            <dd className="mt-1 text-sm text-slate-900">{memberSince}</dd>
          </div>
        </dl>
      </section>
    </div>
  );
}