import { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useAuth } from '../auth/AuthContext';
import {
  fetchOverview,
  fetchAdminUsers,
  updateUserRole,
  updateUserStatus,
  fetchAIAnalytics,
  fetchAccessibilityAnalytics,
  fetchRoutingAnalytics,
  fetchCommunityAnalytics,
  fetchAdminReports,
} from './api';

const tabs = [
  'Overview',
  'Users',
  'Reports',
  'AI',
  'Accessibility',
  'Routing',
  'Community',
] as const;

type Tab = (typeof tabs)[number];

function BarList({ items, labelKey, valueKey }: { items: any[]; labelKey: string; valueKey: string }) {
  const max = Math.max(1, ...items.map((i) => Number(i[valueKey]) || 0));
  return (
    <div className="space-y-2">
      {items.map((item, idx) => (
        <div key={idx} className="flex items-center gap-2 text-sm">
          <span className="w-32 truncate text-slate-600">{String(item[labelKey])}</span>
          <div className="h-2 flex-1 rounded bg-slate-200">
            <div className="h-2 rounded bg-sky-500" style={{ width: `${((Number(item[valueKey]) || 0) / max) * 100}%` }} />
          </div>
          <span className="w-10 text-right text-slate-700">{Number(item[valueKey]) || 0}</span>
        </div>
      ))}
    </div>
  );
}

export function AdminDashboardPage() {
  const { user } = useAuth();
  const [tab, setTab] = useState<Tab>('Overview');
  const queryClient = useQueryClient();

  if (!user || (user.role !== 'admin' && user.role !== 'moderator')) {
    return (
      <div className="rounded-lg border border-red-200 bg-red-50 p-6 text-red-700">
        You do not have access to the admin dashboard.
      </div>
    );
  }

  const overview = useQuery({ queryKey: ['admin', 'overview'], queryFn: fetchOverview, enabled: tab === 'Overview' });
  const users = useQuery({ queryKey: ['admin', 'users'], queryFn: () => fetchAdminUsers({}), enabled: tab === 'Users' });
  const reports = useQuery({ queryKey: ['admin', 'reports'], queryFn: fetchAdminReports, enabled: tab === 'Reports' });
  const ai = useQuery({ queryKey: ['admin', 'ai'], queryFn: fetchAIAnalytics, enabled: tab === 'AI' });
  const accessibility = useQuery({ queryKey: ['admin', 'accessibility'], queryFn: fetchAccessibilityAnalytics, enabled: tab === 'Accessibility' });
  const routing = useQuery({ queryKey: ['admin', 'routing'], queryFn: fetchRoutingAnalytics, enabled: tab === 'Routing' });
  const community = useQuery({ queryKey: ['admin', 'community'], queryFn: fetchCommunityAnalytics, enabled: tab === 'Community' });

  const roleMutation = useMutation({
    mutationFn: ({ id, role }: { id: string; role: string }) => updateUserRole(id, role),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['admin', 'users'] }),
  });
  const statusMutation = useMutation({
    mutationFn: ({ id, is_active }: { id: string; is_active: boolean }) => updateUserStatus(id, is_active),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['admin', 'users'] }),
  });

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold text-slate-900">Admin dashboard</h1>
      <div className="flex flex-wrap gap-2">
        {tabs.map((t) => (
          <button
            key={t}
            type="button"
            onClick={() => setTab(t)}
            className={`rounded-md px-3 py-1.5 text-sm ${tab === t ? 'bg-slate-900 text-white' : 'bg-slate-100 text-slate-700'}`}
          >
            {t}
          </button>
        ))}
      </div>

      {tab === 'Overview' && (
        <div className="space-y-6">
          {overview.isLoading && <p>Loading...</p>}
          {overview.isError && <p className="text-red-600">Failed to load overview.</p>}
          {overview.data && (
            <>
              <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
                <div className="rounded-lg border border-slate-200 bg-white p-4">
                  <p className="text-xs text-slate-500">Users</p>
                  <p className="text-2xl font-semibold">{overview.data.users.total}</p>
                </div>
                <div className="rounded-lg border border-slate-200 bg-white p-4">
                  <p className="text-xs text-slate-500">Reports</p>
                  <p className="text-2xl font-semibold">{overview.data.reports.total}</p>
                </div>
                <div className="rounded-lg border border-slate-200 bg-white p-4">
                  <p className="text-xs text-slate-500">Verified</p>
                  <p className="text-2xl font-semibold">{overview.data.reports.verified}</p>
                </div>
                <div className="rounded-lg border border-slate-200 bg-white p-4">
                  <p className="text-xs text-slate-500">Notifications</p>
                  <p className="text-2xl font-semibold">{overview.data.notifications.total}</p>
                </div>
              </div>
              <div className="grid gap-6 md:grid-cols-2">
                <div className="rounded-lg border border-slate-200 bg-white p-4">
                  <h2 className="mb-3 font-medium">Reports by category</h2>
                  <BarList items={overview.data.reports_by_category} labelKey="category" valueKey="count" />
                </div>
                <div className="rounded-lg border border-slate-200 bg-white p-4">
                  <h2 className="mb-3 font-medium">Reports by severity</h2>
                  <BarList items={overview.data.reports_by_severity} labelKey="severity" valueKey="count" />
                </div>
              </div>
            </>
          )}
        </div>
      )}

      {tab === 'Users' && (
        <div className="space-y-4">
          {users.isLoading && <p>Loading...</p>}
          {users.isError && <p className="text-red-600">Failed to load users.</p>}
          {users.data && (
            <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
              <table className="min-w-full text-sm">
                <thead className="bg-slate-50">
                  <tr>
                    <th className="px-3 py-2 text-left">Name</th>
                    <th className="px-3 py-2 text-left">Email</th>
                    <th className="px-3 py-2 text-left">Role</th>
                    <th className="px-3 py-2 text-left">Active</th>
                    <th className="px-3 py-2 text-left">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {users.data.items.map((u) => (
                    <tr key={u.id} className="border-t border-slate-100">
                      <td className="px-3 py-2">{u.full_name}</td>
                      <td className="px-3 py-2">{u.email}</td>
                      <td className="px-3 py-2">{u.role}</td>
                      <td className="px-3 py-2">{u.is_active ? 'Yes' : 'No'}</td>
                      <td className="px-3 py-2 space-x-2">
                        {user.role === 'admin' && (
                          <>
                            <select
                              value={u.role}
                              onChange={(e) => roleMutation.mutate({ id: u.id, role: e.target.value })}
                              className="rounded border border-slate-300 px-1 py-0.5"
                            >
                              <option value="user">user</option>
                              <option value="moderator">moderator</option>
                              <option value="admin">admin</option>
                            </select>
                            <button
                              type="button"
                              onClick={() => statusMutation.mutate({ id: u.id, is_active: !u.is_active })}
                              className="rounded border border-slate-300 px-2 py-0.5"
                            >
                              {u.is_active ? 'Deactivate' : 'Activate'}
                            </button>
                          </>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {tab === 'Reports' && (
        <div>
          {reports.isLoading && <p>Loading...</p>}
          {reports.data && (
            <div className="space-y-2">
              {reports.data.items.map((r) => (
                <div key={r.id} className="rounded-lg border border-slate-200 bg-white p-3 text-sm">
                  <p className="font-medium">{r.category?.name ?? 'Unknown'} · {r.severity}</p>
                  <p className="text-slate-600">{r.description}</p>
                  <p className="text-xs text-slate-500">{r.verification_status} · {new Date(r.created_at).toLocaleString()}</p>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {tab === 'AI' && (
        <div className="space-y-4">
          {ai.isLoading && <p>Loading...</p>}
          {ai.data && (
            <>
              <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
                <div className="rounded-lg border border-slate-200 bg-white p-4"><p className="text-xs text-slate-500">Images</p><p className="text-2xl font-semibold">{ai.data.images}</p></div>
                <div className="rounded-lg border border-slate-200 bg-white p-4"><p className="text-xs text-slate-500">Analyses</p><p className="text-2xl font-semibold">{ai.data.analyses}</p></div>
                <div className="rounded-lg border border-slate-200 bg-white p-4"><p className="text-xs text-slate-500">Detections</p><p className="text-2xl font-semibold">{ai.data.detections}</p></div>
                <div className="rounded-lg border border-slate-200 bg-white p-4"><p className="text-xs text-slate-500">Without analysis</p><p className="text-2xl font-semibold">{ai.data.images_without_analysis}</p></div>
              </div>
              <p className="text-sm text-slate-600">{ai.data.model_note}</p>
              <BarList items={ai.data.by_raw_label} labelKey="raw_label" valueKey="count" />
            </>
          )}
        </div>
      )}

      {tab === 'Accessibility' && (
        <div>
          {accessibility.isLoading && <p>Loading...</p>}
          {accessibility.data && <BarList items={accessibility.data.report_categories} labelKey="category" valueKey="count" />}
          {accessibility.data && <p className="mt-3 text-sm text-slate-600">{accessibility.data.note}</p>}
        </div>
      )}

      {tab === 'Routing' && (
        <div className="space-y-4">
          {routing.isLoading && <p>Loading...</p>}
          {routing.data && (
            <>
              <div className="grid grid-cols-3 gap-3">
                <div className="rounded-lg border border-slate-200 bg-white p-4"><p className="text-xs text-slate-500">Total</p><p className="text-2xl font-semibold">{routing.data.total}</p></div>
                <div className="rounded-lg border border-slate-200 bg-white p-4"><p className="text-xs text-slate-500">Successful</p><p className="text-2xl font-semibold">{routing.data.successful}</p></div>
                <div className="rounded-lg border border-slate-200 bg-white p-4"><p className="text-xs text-slate-500">Failed</p><p className="text-2xl font-semibold">{routing.data.failed}</p></div>
              </div>
              <BarList items={routing.data.by_profile} labelKey="profile" valueKey="count" />
            </>
          )}
        </div>
      )}

      {tab === 'Community' && (
        <div className="space-y-4">
          {community.isLoading && <p>Loading...</p>}
          {community.data && (
            <>
              <div className="grid grid-cols-2 gap-3">
                <div className="rounded-lg border border-slate-200 bg-white p-4"><p className="text-xs text-slate-500">Verifications</p><p className="text-2xl font-semibold">{community.data.verifications}</p></div>
                <div className="rounded-lg border border-slate-200 bg-white p-4"><p className="text-xs text-slate-500">Votes</p><p className="text-2xl font-semibold">{community.data.votes}</p></div>
              </div>
              <BarList items={community.data.verifications_by_result} labelKey="result" valueKey="count" />
            </>
          )}
        </div>
      )}
    </div>
  );
}