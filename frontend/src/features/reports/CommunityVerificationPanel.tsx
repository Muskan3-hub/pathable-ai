import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useId, useState } from 'react';
import { Alert } from '../../components/Alert';
import { getApiErrorMessage } from '../auth/api';
import { useAuth } from '../auth/AuthContext';
import {
  fetchVerificationHistory,
  removeReportVote,
  setReportVote,
  submitVerification,
} from './api';
import {
  formatAge,
  formatDateTime,
  statusClass,
  statusLabel,
  verificationActionLabel,
} from './labels';
import type {
  Report,
  VerificationAction,
  VerificationSubmitPayload,
  VoteSummary,
  VoteValue,
} from './types';
import { useGeolocation } from './useGeolocation';

const GEO_MESSAGES = {
  denied: 'Location permission was denied. You can still verify without a location.',
  unavailable: 'Your current location is not available now.',
  timeout: 'The location request timed out. Try again.',
  unsupported: 'Location is not available in this browser.',
  generic: 'Could not get your current location.',
};

type CommunityVerificationPanelProps = {
  report: Report;
  compact?: boolean;
};

function impactText(impact: number): string {
  const rounded = Math.round(impact * 10) / 10;
  if (rounded > 0) {
    return `+${rounded}`;
  }
  return String(rounded);
}

export function CommunityVerificationPanel({
  report,
  compact = false,
}: CommunityVerificationPanelProps) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const commentId = useId();
  const reactivateId = useId();

  const trust = report.trust ?? null;
  const isReporter = Boolean(user && user.id === report.reporter.id);
  const viewer = trust?.viewer ?? null;
  const hasActiveVerification = viewer?.has_active_verification ?? false;
  const currentVote = viewer?.vote ?? null;
  const needsReactivation =
    report.verification_status === 'expired' ||
    report.verification_status === 'rejected';
  const canAct = !isReporter && !(hasActiveVerification && !needsReactivation);

  const [comment, setComment] = useState('');
  const [attachedLocation, setAttachedLocation] = useState<{
    latitude: number;
    longitude: number;
    accuracy: number | null;
  } | null>(null);
  const [reactivate, setReactivate] = useState(false);
  const [pendingAction, setPendingAction] = useState<VerificationAction | null>(
    null,
  );
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionNotice, setActionNotice] = useState<string | null>(null);
  const [voteError, setVoteError] = useState<string | null>(null);

  const geolocation = useGeolocation(
    (latitude, longitude, accuracy) => {
      setAttachedLocation({ latitude, longitude, accuracy });
    },
    GEO_MESSAGES,
  );

  const historyQuery = useQuery({
    queryKey: ['reports', 'verifications', report.id],
    queryFn: () => fetchVerificationHistory(report.id),
    staleTime: 10_000,
  });

  const verifyMutation = useMutation({
    mutationFn: (payload: VerificationSubmitPayload) =>
      submitVerification(report.id, payload),
    onSuccess: (updated) => {
      setPendingAction(null);
      setActionError(null);
      setComment('');
      setReactivate(false);
      queryClient.setQueryData(['reports', 'detail', report.id], updated);
      void queryClient.invalidateQueries({
        queryKey: ['reports', 'verifications', report.id],
      });
      void queryClient.invalidateQueries({ queryKey: ['map'] });
      setActionNotice(
        `Verification saved. Current status: ${statusLabel(updated.verification_status)}.`,
      );
    },
    onError: (error) => {
      setPendingAction(null);
      setActionError(
        getApiErrorMessage(error, 'Could not save the verification. Try again.'),
      );
    },
  });

  function applyVoteSummary(summary: VoteSummary) {
    queryClient.setQueryData<Report | undefined>(
      ['reports', 'detail', report.id],
      (current) => {
        if (!current || !current.trust) {
          return current;
        }
        return {
          ...current,
          trust: {
            ...current.trust,
            upvote_count: summary.upvote_count,
            downvote_count: summary.downvote_count,
            viewer: current.trust.viewer
              ? { ...current.trust.viewer, vote: summary.viewer_vote }
              : current.trust.viewer,
          },
        };
      },
    );
    void queryClient.invalidateQueries({
      queryKey: ['reports', 'detail', report.id],
    });
    void queryClient.invalidateQueries({ queryKey: ['map'] });
  }

  const voteMutation = useMutation({
    mutationFn: (vote: VoteValue) => setReportVote(report.id, vote),
    onSuccess: (summary) => {
      setVoteError(null);
      applyVoteSummary(summary);
    },
    onError: (error) => {
      setVoteError(getApiErrorMessage(error, 'Could not save the vote. Try again.'));
    },
  });

  const removeVoteMutation = useMutation({
    mutationFn: () => removeReportVote(report.id),
    onSuccess: (summary) => {
      setVoteError(null);
      applyVoteSummary(summary);
    },
    onError: (error) => {
      setVoteError(getApiErrorMessage(error, 'Could not remove the vote. Try again.'));
    },
  });

  function submitAction(action: VerificationAction) {
    setActionError(null);
    setActionNotice(null);
    if (!user) {
      setActionError('Log in to verify this report.');
      return;
    }
    if (isReporter) {
      setActionError('You cannot verify your own report.');
      return;
    }
    if (hasActiveVerification && !needsReactivation) {
      setActionError('You already have an active verification for this report.');
      return;
    }
    if (needsReactivation) {
      if (action !== 'confirmed') {
        setActionError('Only a confirmation can reactivate this report.');
        return;
      }
      if (!reactivate) {
        setActionError(
          'Tick the reactivate box to confirm this report again.',
        );
        return;
      }
    }
    const payload: VerificationSubmitPayload = { action };
    const cleanComment = comment.trim();
    if (cleanComment) {
      payload.comment = cleanComment;
    }
    if (attachedLocation) {
      payload.latitude = attachedLocation.latitude;
      payload.longitude = attachedLocation.longitude;
    }
    if (needsReactivation) {
      payload.reactivate = true;
    }
    setPendingAction(action);
    verifyMutation.mutate(payload);
  }

  function submitVote(vote: VoteValue) {
    setVoteError(null);
    if (!user) {
      setVoteError('Log in to vote on this report.');
      return;
    }
    if (isReporter) {
      setVoteError('You cannot vote on your own report.');
      return;
    }
    voteMutation.mutate(vote);
  }

  function removeVote() {
    setVoteError(null);
    removeVoteMutation.mutate();
  }

  const actionButtons: {
    action: VerificationAction;
    label: string;
    pendingLabel: string;
    className: string;
  }[] = [
    {
      action: 'confirmed',
      label: 'Confirm obstruction',
      pendingLabel: 'Saving…',
      className:
        'border-emerald-300 bg-white text-emerald-800 hover:bg-emerald-50 focus-visible:outline-emerald-500',
    },
    {
      action: 'removed',
      label: 'Report removed',
      pendingLabel: 'Saving…',
      className:
        'border-amber-300 bg-white text-amber-800 hover:bg-amber-50 focus-visible:outline-amber-500',
    },
    {
      action: 'incorrect',
      label: 'Report incorrect',
      pendingLabel: 'Saving…',
      className:
        'border-red-300 bg-white text-red-700 hover:bg-red-50 focus-visible:outline-red-500',
    },
  ];

  const headingClass = compact
    ? 'text-xs font-semibold text-slate-900'
    : 'text-base font-semibold text-slate-900';
  const sectionClass = compact
    ? 'space-y-2 rounded-lg border border-slate-200 bg-white p-2'
    : 'rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6';

  return (
    <section aria-label="Community verification" className={sectionClass}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className={headingClass}>Community verification</h2>
        <span
          className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-medium ring-1 ring-inset ${statusClass(report.verification_status)}`}
        >
          Status: {statusLabel(report.verification_status)}
        </span>
      </div>

      {trust && (
        <div className="mt-2 rounded-lg bg-slate-50 p-2.5 text-xs text-slate-700">
          <p className="font-semibold text-slate-900">
            {trust.status_explanation.headline}
          </p>
          <p className="mt-0.5 leading-relaxed">
            {trust.status_explanation.reason}
          </p>
        </div>
      )}

      <dl className="mt-3 grid grid-cols-2 gap-2 text-xs sm:grid-cols-3">
        <div className="rounded-lg border border-slate-200 p-2">
          <dt className="font-medium text-slate-500">Confirmations</dt>
          <dd className="mt-0.5 text-base font-semibold text-slate-900">
            {trust ? trust.confirmation_count : 0}
          </dd>
        </div>
        <div className="rounded-lg border border-slate-200 p-2">
          <dt className="font-medium text-slate-500">Rejection reports</dt>
          <dd className="mt-0.5 text-base font-semibold text-slate-900">
            {trust ? trust.rejection_count : 0}
          </dd>
        </div>
        <div className="rounded-lg border border-slate-200 p-2">
          <dt className="font-medium text-slate-500">Upvotes</dt>
          <dd className="mt-0.5 text-base font-semibold text-slate-900">
            {trust ? trust.upvote_count : 0}
          </dd>
        </div>
        <div className="rounded-lg border border-slate-200 p-2">
          <dt className="font-medium text-slate-500">Downvotes</dt>
          <dd className="mt-0.5 text-base font-semibold text-slate-900">
            {trust ? trust.downvote_count : 0}
          </dd>
        </div>
        <div className="rounded-lg border border-slate-200 p-2">
          <dt className="font-medium text-slate-500">Credibility score</dt>
          <dd className="mt-0.5 text-base font-semibold text-slate-900">
            {trust ? `${trust.credibility.score.toFixed(1)} / 100` : 'Not available yet'}
          </dd>
        </div>
        <div className="rounded-lg border border-slate-200 p-2">
          <dt className="font-medium text-slate-500">Report age</dt>
          <dd className="mt-0.5 text-base font-semibold text-slate-900">
            {formatAge(report.created_at)}
          </dd>
        </div>
      </dl>

      {trust && (
        <div className="mt-3 rounded-lg border border-sky-200 bg-sky-50 p-2.5 text-xs text-sky-900">
          <details>
            <summary className="cursor-pointer font-semibold">
              Why this score?
            </summary>
            <ul className="mt-2 space-y-1">
              {trust.credibility.factors.map((factor) => (
                <li key={factor.key} data-testid={`credibility-factor-${factor.key}`}>
                  <span className="font-semibold">{factor.label}</span>{' '}
                  <span className="font-mono">{impactText(factor.impact)}</span>
                  <span className="block text-[11px] leading-snug text-sky-800">
                    {factor.detail}
                  </span>
                </li>
              ))}
            </ul>
            <p className="mt-2 text-[11px] leading-snug text-sky-800">
              {trust.credibility.disclaimer}
            </p>
          </details>
        </div>
      )}

      {needsReactivation && (
        <div className="mt-3 rounded-lg border border-amber-200 bg-amber-50 p-2.5 text-xs text-amber-900">
          <p className="font-semibold">Reactivation needed</p>
          <p className="mt-0.5 leading-relaxed">
            This report is {statusLabel(report.verification_status).toLowerCase()}.
            It needs a fresh confirmation before it becomes active again.
          </p>
          {!isReporter && (
            <label
              htmlFor={reactivateId}
              className="mt-2 flex cursor-pointer items-start gap-2 font-medium"
            >
              <input
                id={reactivateId}
                type="checkbox"
                checked={reactivate}
                onChange={(event) => setReactivate(event.target.checked)}
                className="mt-0.5 h-4 w-4 rounded border-amber-400 text-sky-600 focus:ring-sky-500"
              />
              Reactivate this report with my confirmation
            </label>
          )}
        </div>
      )}

      <div className="mt-3">
        <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
          Community votes
        </h3>
        {isReporter && (
          <p className="mt-1 text-xs text-slate-500">
            You reported this obstruction. You cannot vote on your own report.
          </p>
        )}
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => submitVote('upvote')}
            aria-pressed={currentVote === 'upvote'}
            disabled={isReporter || voteMutation.isPending || removeVoteMutation.isPending}
            className={`rounded-lg border px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 disabled:cursor-not-allowed disabled:opacity-60 ${
              currentVote === 'upvote'
                ? 'border-emerald-500 bg-emerald-50 text-emerald-800'
                : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-50'
            }`}
          >
            Upvote
          </button>
          <button
            type="button"
            onClick={() => submitVote('downvote')}
            aria-pressed={currentVote === 'downvote'}
            disabled={isReporter || voteMutation.isPending || removeVoteMutation.isPending}
            className={`rounded-lg border px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 disabled:cursor-not-allowed disabled:opacity-60 ${
              currentVote === 'downvote'
                ? 'border-red-500 bg-red-50 text-red-700'
                : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-50'
            }`}
          >
            Downvote
          </button>
          {currentVote && !isReporter && (
            <button
              type="button"
              onClick={removeVote}
              disabled={removeVoteMutation.isPending || voteMutation.isPending}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-60"
            >
              Remove vote
            </button>
          )}
        </div>
        {voteError && (
          <p role="alert" className="mt-1.5 text-xs font-medium text-red-600">
            {voteError}
          </p>
        )}
      </div>

      <div className="mt-4 border-t border-slate-200 pt-3">
        <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
          Verify this obstruction
        </h3>
        {isReporter && (
          <p className="mt-1 text-xs text-slate-500">
            You reported this obstruction. You cannot verify your own report.
            Another user must check it.
          </p>
        )}
        {!isReporter && hasActiveVerification && !needsReactivation && (
          <p className="mt-1 text-xs text-slate-500">
            You already verified this report. You can still change your vote.
          </p>
        )}

        <div className="mt-2">
          <label
            htmlFor={commentId}
            className="block text-xs font-medium text-slate-600"
          >
            Verification comment (optional)
          </label>
          <textarea
            id={commentId}
            rows={compact ? 2 : 3}
            maxLength={1000}
            value={comment}
            onChange={(event) => setComment(event.target.value)}
            disabled={verifyMutation.isPending}
            placeholder="What did you see at the location?"
            className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 shadow-sm placeholder:text-slate-400 focus:border-sky-500 focus:outline-none focus:ring-2 focus:ring-sky-200 disabled:opacity-60"
          />
        </div>

        <div className="mt-2 flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={geolocation.locate}
            disabled={geolocation.status === 'locating' || verifyMutation.isPending}
            className="rounded-lg border border-sky-600 bg-white px-2.5 py-1.5 text-xs font-semibold text-sky-700 hover:bg-sky-50 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {geolocation.status === 'locating'
              ? 'Locating…'
              : 'Attach my location'}
          </button>
          {attachedLocation && (
            <>
              <span className="text-[11px] text-slate-600">
                Location attached: {attachedLocation.latitude.toFixed(5)},{' '}
                {attachedLocation.longitude.toFixed(5)}
              </span>
              <button
                type="button"
                onClick={() => setAttachedLocation(null)}
                className="text-[11px] font-medium text-slate-600 underline hover:text-slate-800"
              >
                Remove location
              </button>
            </>
          )}
        </div>
        {geolocation.status === 'error' && geolocation.error && (
          <p role="alert" className="mt-1.5 text-xs font-medium text-red-600">
            {geolocation.error}
          </p>
        )}

        <div className="mt-3 flex flex-wrap gap-2">
          {actionButtons.map((item) => {
            const isPending = verifyMutation.isPending && pendingAction === item.action;
            const blockedInactive =
              needsReactivation && item.action !== 'confirmed';
            const disabled =
              !canAct ||
              verifyMutation.isPending ||
              pendingAction !== null ||
              blockedInactive;
            return (
              <button
                key={item.action}
                type="button"
                onClick={() => submitAction(item.action)}
                disabled={disabled}
                className={`rounded-lg border px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 disabled:cursor-not-allowed disabled:opacity-60 ${item.className}`}
              >
                {isPending ? item.pendingLabel : item.label}
              </button>
            );
          })}
        </div>

        {actionError && (
          <div className="mt-2">
            <Alert>{actionError}</Alert>
          </div>
        )}
        {actionNotice && (
          <div className="mt-2">
            <Alert tone="success">{actionNotice}</Alert>
          </div>
        )}
      </div>

      <div className="mt-4 border-t border-slate-200 pt-3">
        <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
          Verification history
        </h3>
        {historyQuery.isPending && (
          <p role="status" className="mt-1 text-xs text-slate-500">
            Loading verification history…
          </p>
        )}
        {historyQuery.isError && (
          <p role="alert" className="mt-1 text-xs font-medium text-red-600">
            Could not load verification history.
          </p>
        )}
        {historyQuery.data && historyQuery.data.length === 0 && (
          <p className="mt-1 text-xs text-slate-500">
            No verification activity yet.
          </p>
        )}
        {historyQuery.data && historyQuery.data.length > 0 && (
          <ul className="mt-2 space-y-2">
            {historyQuery.data.map((item) => (
              <li
                key={item.id}
                className="rounded-lg border border-slate-200 p-2 text-xs text-slate-700"
              >
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="font-semibold text-slate-900">
                    {item.verifier.full_name}
                  </span>
                  <span>· {verificationActionLabel(item.action)}</span>
                  <span
                    className={`rounded-full px-1.5 py-0.5 text-[10px] font-medium ring-1 ring-inset ${
                      item.active
                        ? 'bg-emerald-50 text-emerald-700 ring-emerald-600/20'
                        : 'bg-slate-100 text-slate-600 ring-slate-500/20'
                    }`}
                  >
                    {item.active ? 'Active' : 'Superseded'}
                  </span>
                </div>
                {item.comment && (
                  <p className="mt-1 whitespace-pre-line text-slate-700">
                    “{item.comment}”
                  </p>
                )}
                <p className="mt-1 text-[11px] text-slate-500">
                  {formatDateTime(item.created_at)}
                  {item.latitude !== null && item.longitude !== null
                    ? ` · location ${item.latitude.toFixed(5)}, ${item.longitude.toFixed(5)}`
                    : ''}
                </p>
                {item.superseded_at && (
                  <p className="mt-0.5 text-[11px] text-slate-500">
                    Replaced {formatDateTime(item.superseded_at)}
                  </p>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
