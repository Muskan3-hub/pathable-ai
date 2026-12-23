import { Alert } from '../../components/Alert';
import {
  severityClass,
  severityLabel,
  statusClass,
  statusLabel,
} from '../reports/labels';
import { RADIUS_OPTIONS } from './config';
import { formatDistance } from './markers';
import type { NearbyObstruction, NearbyObstructionList } from './types';

type NearbyPanelProps = {
  hasLocation: boolean;
  radiusM: number;
  onRadiusChange: (radius: number) => void;
  active: boolean;
  onStart: () => void;
  onStop: () => void;
  data: NearbyObstructionList | undefined;
  isPending: boolean;
  isFetching: boolean;
  isError: boolean;
  errorMessage: string | null;
  onRetry: () => void;
  onPageChange: (page: number) => void;
  onShowReport: (report: NearbyObstruction) => void;
};

export function NearbyPanel({
  hasLocation,
  radiusM,
  onRadiusChange,
  active,
  onStart,
  onStop,
  data,
  isPending,
  isFetching,
  isError,
  errorMessage,
  onRetry,
  onPageChange,
  onShowReport,
}: NearbyPanelProps) {
  const items = data?.items ?? [];

  return (
    <section
      aria-label="Nearby reports"
      className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm"
    >
      <div className="flex items-start justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">
            Nearby reports
          </h2>
          <p className="mt-0.5 text-xs text-slate-500">
            Closest obstructions first, using your current location.
          </p>
        </div>
        {active && (
          <button
            type="button"
            onClick={onStop}
            className="shrink-0 rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500"
          >
            Back to map area
          </button>
        )}
      </div>

      <div className="mt-3">
        <label
          htmlFor="map-radius"
          className="block text-xs font-medium text-slate-600"
        >
          Search radius
        </label>
        <select
          id="map-radius"
          value={radiusM}
          onChange={(event) => onRadiusChange(Number(event.target.value))}
          className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm text-slate-900 shadow-sm focus:border-sky-500 focus:outline-none focus:ring-2 focus:ring-sky-200"
        >
          {RADIUS_OPTIONS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      </div>

      {!hasLocation && (
        <p className="mt-3 text-xs text-slate-600">
          Use <strong>Locate me</strong> to set your position. Then you can
          find obstructions near you.
        </p>
      )}

      {hasLocation && !active && (
        <button
          type="button"
          onClick={onStart}
          className="mt-3 w-full rounded-lg bg-sky-600 px-3 py-2 text-sm font-semibold text-white transition-colors hover:bg-sky-500 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-600"
        >
          Find nearby reports
        </button>
      )}

      {active && (
        <div className="mt-3 space-y-2">
          <p className="text-xs text-slate-600">
            Within{' '}
            {RADIUS_OPTIONS.find((option) => option.value === radiusM)?.label ??
              formatDistance(radiusM)}{' '}
            of your location
            {data && data.total > 0
              ? ` · ${data.total} ${data.total === 1 ? 'report' : 'reports'}`
              : ''}
            {isFetching ? ' · Updating…' : ''}
          </p>

          {isPending && !data && (
            <p role="status" className="text-xs text-slate-600">
              Searching near you…
            </p>
          )}
          {isError && (
            <Alert>
              {errorMessage ?? 'Could not load nearby reports.'}{' '}
              <button
                type="button"
                onClick={onRetry}
                className="font-semibold underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500"
              >
                Retry
              </button>
            </Alert>
          )}
          {data && items.length === 0 && !isFetching && (
            <p className="rounded-lg border border-dashed border-slate-300 px-3 py-4 text-center text-xs text-slate-500">
              No obstructions found within this radius.
            </p>
          )}

          {items.length > 0 && (
            <ul aria-label="Nearby report list" className="space-y-2">
              {items.map((item) => (
                <li key={item.id}>
                  <button
                    type="button"
                    onClick={() => onShowReport(item)}
                    className="w-full rounded-lg border border-slate-200 px-3 py-2 text-left transition-colors hover:border-sky-300 hover:bg-sky-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500"
                  >
                    <span className="flex items-start justify-between gap-2">
                      <span className="text-xs font-semibold text-slate-900">
                        {item.category.name}
                      </span>
                      <span className="shrink-0 font-mono text-xs font-medium text-sky-700">
                        {formatDistance(item.distance_m)}
                      </span>
                    </span>
                    <span className="mt-1 flex flex-wrap gap-1.5">
                      <span
                        className={`inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-medium ring-1 ring-inset ${severityClass(item.severity)}`}
                      >
                        {severityLabel(item.severity)}
                      </span>
                      <span
                        className={`inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-medium ring-1 ring-inset ${statusClass(item.verification_status)}`}
                      >
                        {statusLabel(item.verification_status)}
                      </span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}

          {data && data.pages > 1 && (
            <div className="flex items-center justify-between gap-2 pt-1">
              <span className="text-xs text-slate-600">
                Page {data.page} of {data.pages}
              </span>
              <div className="flex gap-1.5">
                <button
                  type="button"
                  onClick={() => onPageChange(data.page - 1)}
                  disabled={data.page <= 1 || isFetching}
                  className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  Previous
                </button>
                <button
                  type="button"
                  onClick={() => onPageChange(data.page + 1)}
                  disabled={data.page >= data.pages || isFetching}
                  className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  Next
                </button>
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
