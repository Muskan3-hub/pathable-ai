import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { Alert } from '../../components/Alert';
import { getApiErrorMessage } from '../auth/api';
import { deleteReport, fetchMyReports } from './api';
import {
  STATUS_OPTIONS,
  formatDateTime,
  severityClass,
  severityLabel,
  statusClass,
  statusLabel,
} from './labels';
import type { VerificationStatus } from './types';

const PAGE_SIZE = 5;

export function MyReportsPage() {
  const queryClient = useQueryClient();
  const location = useLocation();
  const notice = (location.state as { notice?: string } | null)?.notice ?? null;

  const [page, setPage] = useState(1);
  const [statusFilter, setStatusFilter] = useState<'' | VerificationStatus>('');
  const [deleteTargetId, setDeleteTargetId] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const reportsQuery = useQuery({
    queryKey: ['reports', 'mine', page, statusFilter],
    queryFn: () =>
      fetchMyReports({
        page,
        page_size: PAGE_SIZE,
        status: statusFilter || undefined,
      }),
  });

  const deleteMutation = useMutation({
    mutationFn: (reportId: string) => deleteReport(reportId),
    onSuccess: async () => {
      setDeleteTargetId(null);
      setActionError(null);
      await queryClient.invalidateQueries({ queryKey: ['reports'] });
    },
    onError: (error) => {
      setActionError(getApiErrorMessage(error, 'Could not delete the report. Try again.'));
    },
  });

  const data = reportsQuery.data;
  const items = data?.items ?? [];

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">My reports</h1>
          <p className="mt-1 text-sm text-slate-600">
            Reports you have submitted and their current status.
          </p>
        </div>
        <Link
          to="/reports/new"
          className="rounded-lg bg-sky-600 px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-sky-500 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-600"
        >
          Report an obstruction
        </Link>
      </div>

      {notice && <Alert tone="success">{notice}</Alert>}
      {actionError && <Alert>{actionError}</Alert>}

      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3 shadow-sm">
        <label htmlFor="my-reports-status" className="text-sm font-medium text-slate-700">
          Filter by status
        </label>
        <select
          id="my-reports-status"
          value={statusFilter}
          onChange={(event) => {
            setStatusFilter(event.target.value as '' | VerificationStatus);
            setPage(1);
          }}
          className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-900 shadow-sm focus:border-sky-500 focus:outline-none focus:ring-2 focus:ring-sky-200"
        >
          <option value="">All statuses</option>
          {STATUS_OPTIONS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      </div>

      {reportsQuery.isPending && (
        <p role="status" className="text-sm text-slate-600">
          Loading your reports…
        </p>
      )}

      {reportsQuery.isError && (
        <Alert>
          {getApiErrorMessage(reportsQuery.error, 'Could not load your reports. Try again.')}
        </Alert>
      )}

      {data && items.length === 0 && (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white px-6 py-10 text-center">
          <p className="text-sm font-medium text-slate-700">No reports found.</p>
          <p className="mt-1 text-sm text-slate-500">
            {statusFilter
              ? 'No reports have this status.'
              : 'You have not submitted any reports yet.'}
          </p>
        </div>
      )}

      {data && items.length > 0 && (
        <ul className="space-y-4">
          {items.map((report) => (
            <li
              key={report.id}
              className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5"
            >
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <h2 className="text-base font-semibold text-slate-900">
                    {report.category.name}
                  </h2>
                  <p className="mt-0.5 text-xs text-slate-500">
                    Reported {formatDateTime(report.created_at)}
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`inline-flex items-center rounded-full px-2.5 py-1 text-xs font-medium ring-1 ring-inset ${severityClass(report.severity)}`}
                  >
                    {severityLabel(report.severity)} severity
                  </span>
                  <span
                    className={`inline-flex items-center rounded-full px-2.5 py-1 text-xs font-medium ring-1 ring-inset ${statusClass(report.verification_status)}`}
                  >
                    {statusLabel(report.verification_status)}
                  </span>
                </div>
              </div>

              <p className="mt-2 line-clamp-2 text-sm text-slate-600">
                {report.description}
              </p>

              {deleteTargetId === report.id ? (
                <div
                  role="group"
                  aria-label="Confirm delete report"
                  className="mt-4 rounded-lg border border-red-200 bg-red-50 p-3"
                >
                  <p className="text-sm font-medium text-red-800">
                    Delete this report? This action cannot be undone.
                  </p>
                  <div className="mt-3 flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={() => deleteMutation.mutate(report.id)}
                      disabled={deleteMutation.isPending}
                      className="rounded-lg bg-red-600 px-3 py-1.5 text-sm font-semibold text-white transition-colors hover:bg-red-500 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-red-600 disabled:cursor-not-allowed disabled:opacity-60"
                    >
                      {deleteMutation.isPending ? 'Deleting…' : 'Confirm delete'}
                    </button>
                    <button
                      type="button"
                      onClick={() => setDeleteTargetId(null)}
                      disabled={deleteMutation.isPending}
                      className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500 disabled:cursor-not-allowed disabled:opacity-60"
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              ) : (
                <div className="mt-4 flex flex-wrap items-center gap-2">
                  <Link
                    to={`/reports/${report.id}`}
                    className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500"
                  >
                    View details
                  </Link>
                  <Link
                    to={`/reports/${report.id}?edit=1`}
                    className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500"
                  >
                    Edit
                  </Link>
                  <button
                    type="button"
                    onClick={() => {
                      setActionError(null);
                      setDeleteTargetId(report.id);
                    }}
                    className="rounded-lg border border-red-300 bg-white px-3 py-1.5 text-sm font-medium text-red-700 transition-colors hover:bg-red-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-red-500"
                  >
                    Delete
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}

      {data && data.total > 0 && (
        <nav
          aria-label="My reports pagination"
          className="flex flex-wrap items-center justify-between gap-3"
        >
          <p className="text-sm text-slate-600">
            Page {data.page} of {Math.max(data.pages, 1)} · {data.total}{' '}
            {data.total === 1 ? 'report' : 'reports'}
          </p>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => setPage((current) => Math.max(1, current - 1))}
              disabled={page <= 1 || reportsQuery.isFetching}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500 disabled:cursor-not-allowed disabled:opacity-50"
            >
              Previous
            </button>
            <button
              type="button"
              onClick={() => setPage((current) => current + 1)}
              disabled={page >= data.pages || reportsQuery.isFetching}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500 disabled:cursor-not-allowed disabled:opacity-50"
            >
              Next
            </button>
          </div>
        </nav>
      )}
    </div>
  );
}
