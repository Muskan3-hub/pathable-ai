import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import type { Marker as LeafletMarker } from 'leaflet';
import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { getApiErrorMessage } from '../auth/api';
import {
  fetchReport,
  imageAbsoluteUrl,
  submitVerification,
} from '../reports/api';
import { CommunityVerificationPanel } from '../reports/CommunityVerificationPanel';
import {
  formatConfidence,
  formatDateTime,
  severityClass,
  severityLabel,
  statusClass,
  statusLabel,
} from '../reports/labels';
import type { ImageAnalysis } from '../reports/types';
import { buildMarkerIcon } from './markers';
import type { MapObstruction } from './types';
import { Marker, Popup } from 'react-leaflet';

function AiSummary({ analyses }: { analyses: ImageAnalysis[] }) {
  if (analyses.length === 0) {
    return <p className="text-xs text-slate-500">No AI analysis yet.</p>;
  }
  const detections = analyses.flatMap((analysis) => analysis.detections);
  return (
    <div className="rounded-lg bg-slate-50 p-2">
      <p className="text-xs font-semibold text-slate-700">
        AI detection summary ({detections.length}{' '}
        {detections.length === 1 ? 'target' : 'targets'})
      </p>
      {detections.length === 0 ? (
        <p className="mt-1 text-xs text-slate-600">
          AI analysis found no target objects.
        </p>
      ) : (
        <ul className="mt-1 space-y-0.5 text-xs text-slate-600">
          {detections.slice(0, 4).map((detection) => (
            <li key={detection.id}>
              {detection.raw_label} · {detection.obstruction_class_label}{' '}
              <span className="font-mono">
                {formatConfidence(detection.confidence)}
              </span>
            </li>
          ))}
          {detections.length > 4 && (
            <li>+{detections.length - 4} more in the full report.</li>
          )}
        </ul>
      )}
      <p className="mt-1 text-[11px] leading-snug text-slate-500">
        AI results are hints, not proof. They do not confirm an obstruction.
      </p>
    </div>
  );
}

function InactiveReactivationBox({ report }: { report: MapObstruction }) {
  const queryClient = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const reactivateMutation = useMutation({
    mutationFn: () =>
      submitVerification(report.id, { action: 'confirmed', reactivate: true }),
    onSuccess: () => {
      setError(null);
      setNotice('Report reactivated with your confirmation.');
      void queryClient.invalidateQueries({ queryKey: ['map'] });
      void queryClient.invalidateQueries({
        queryKey: ['reports', 'detail', report.id],
      });
      void queryClient.invalidateQueries({
        queryKey: ['reports', 'verifications', report.id],
      });
    },
    onError: (mutationError) => {
      setNotice(null);
      setError(
        getApiErrorMessage(
          mutationError,
          'Could not reactivate this report. Try again.',
        ),
      );
    },
  });

  const inactiveLabel = statusLabel(report.verification_status).toLowerCase();
  return (
    <div className="rounded-lg border border-amber-200 bg-amber-50 p-2 text-xs text-amber-900">
      <p className="font-semibold">Reactivation needed</p>
      <p className="mt-0.5 leading-relaxed">
        This report is {inactiveLabel}. Confirm it again to make it active.
        Old verification records stay in the history.
      </p>
      <button
        type="button"
        onClick={() => reactivateMutation.mutate()}
        disabled={reactivateMutation.isPending}
        className="mt-2 rounded-lg bg-sky-600 px-3 py-1.5 text-xs font-semibold text-white transition-colors hover:bg-sky-500 disabled:cursor-not-allowed disabled:opacity-60"
      >
        {reactivateMutation.isPending
          ? 'Reactivating…'
          : 'Confirm and reactivate'}
      </button>
      {error && (
        <p role="alert" className="mt-1.5 font-medium text-red-700">
          {error}
        </p>
      )}
      {notice && (
        <p role="status" className="mt-1.5 font-medium text-emerald-700">
          {notice}
        </p>
      )}
    </div>
  );
}

function ObstructionPopup({ report }: { report: MapObstruction }) {
  const detailQuery = useQuery({
    queryKey: ['reports', 'detail', report.id],
    queryFn: () => fetchReport(report.id),
    staleTime: 15_000,
  });
  const detail = detailQuery.data;
  const firstImage = detail?.images[0] ?? null;
  const analyses =
    detail?.images
      .map((image) => image.analysis)
      .filter((analysis): analysis is ImageAnalysis => Boolean(analysis)) ?? [];

  return (
    <div
      data-testid="obstruction-popup"
      className="max-h-[420px] min-w-[260px] space-y-2 overflow-y-auto text-sm text-slate-800"
    >
      <div>
        <p className="text-sm font-semibold leading-snug text-slate-900">
          {report.category.name}
        </p>
        <div className="mt-1 flex flex-wrap gap-1.5">
          <span
            className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-medium ring-1 ring-inset ${severityClass(report.severity)}`}
          >
            {severityLabel(report.severity)} severity
          </span>
          <span
            className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-medium ring-1 ring-inset ${statusClass(report.verification_status)}`}
          >
            {statusLabel(report.verification_status)}
          </span>
        </div>
      </div>

      <p className="whitespace-pre-line text-xs leading-relaxed text-slate-700">
        {detail ? detail.description : report.description}
      </p>

      <dl className="grid grid-cols-2 gap-x-3 gap-y-1 text-[11px] text-slate-600">
        <div>
          <dt className="font-medium text-slate-500">Report date</dt>
          <dd>{formatDateTime(report.created_at)}</dd>
        </div>
        <div>
          <dt className="font-medium text-slate-500">Location</dt>
          <dd className="font-mono">
            {report.latitude.toFixed(5)}, {report.longitude.toFixed(5)}
          </dd>
        </div>
      </dl>

      {detailQuery.isPending && (
        <p role="status" className="text-xs text-slate-500">
          Loading report details…
        </p>
      )}
      {detailQuery.isError &&
        (report.verification_status === 'expired' ||
        report.verification_status === 'rejected') && (
          <InactiveReactivationBox report={report} />
        )}
      {detailQuery.isError &&
        report.verification_status !== 'expired' &&
        report.verification_status !== 'rejected' && (
          <p className="text-xs text-red-600">
            {getApiErrorMessage(
              detailQuery.error,
              'Could not load full report details.',
            )}
          </p>
        )}

      {detail && (
        <>
          {firstImage ? (
            <a
              href={imageAbsoluteUrl(firstImage.url)}
              target="_blank"
              rel="noreferrer"
              className="block overflow-hidden rounded-lg border border-slate-200"
            >
              <img
                src={imageAbsoluteUrl(firstImage.url)}
                alt={`Report image for ${report.category.name}`}
                loading="lazy"
                className="h-28 w-full object-cover"
              />
            </a>
          ) : (
            <p className="text-xs text-slate-500">No image available.</p>
          )}
        </>
      )}

      {detail ? (
        <>
          <AiSummary analyses={analyses} />
          <CommunityVerificationPanel report={detail} compact />
        </>
      ) : (
        <p className="text-xs text-slate-500">
          AI summary loads with the report details.
        </p>
      )}

      <Link
        to={`/reports/${report.id}`}
        className="inline-block rounded-lg bg-sky-600 px-3 py-1.5 text-xs font-semibold text-white transition-colors hover:bg-sky-500 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-600"
      >
        View full report
      </Link>
    </div>
  );
}

type ObstructionMarkerProps = {
  report: MapObstruction;
  active: boolean;
  onSelect: (reportId: string) => void;
  onClose: (reportId: string) => void;
};

export function ObstructionMarker({
  report,
  active,
  onSelect,
  onClose,
}: ObstructionMarkerProps) {
  const markerRef = useRef<LeafletMarker | null>(null);
  const activeRef = useRef(active);
  activeRef.current = active;

  useEffect(() => {
    if (active) {
      markerRef.current?.openPopup();
    }
  }, [active]);

  const title = `${report.category.name} · ${severityLabel(report.severity)} severity · ${statusLabel(report.verification_status)}`;

  return (
    <Marker
      ref={markerRef}
      position={[report.latitude, report.longitude]}
      icon={buildMarkerIcon(report.severity, report.verification_status)}
      title={title}
      alt={title}
      keyboard
      eventHandlers={{
        click: () => onSelect(report.id),
        popupclose: () => {
          if (activeRef.current) {
            onClose(report.id);
          }
        },
      }}
    >
      <Popup autoPan={false} closeOnEscapeKey>
        {active && <ObstructionPopup report={report} />}
      </Popup>
    </Marker>
  );
}
