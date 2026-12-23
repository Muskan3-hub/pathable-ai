import { useSystemStatus } from './useSystemStatus';

type Tone = 'ok' | 'error' | 'pending';

type Status = {
  tone: Tone;
  value: string;
};

const badgeClasses: Record<Tone, string> = {
  ok: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20',
  error: 'bg-red-50 text-red-700 ring-red-600/20',
  pending: 'bg-slate-100 text-slate-600 ring-slate-500/20',
};

const dotClasses: Record<Tone, string> = {
  ok: 'bg-emerald-500',
  error: 'bg-red-500',
  pending: 'bg-slate-400 animate-pulse',
};

function status(tone: Tone, value: string): Status {
  return { tone, value };
}

type StatusRowProps = {
  label: string;
  description: string;
  status: Status;
};

function StatusRow({ label, description, status: rowStatus }: StatusRowProps) {
  return (
    <li className="flex items-center justify-between gap-4 py-3">
      <div className="min-w-0">
        <p className="text-sm font-medium text-slate-900">{label}</p>
        <p className="truncate text-xs text-slate-500">{description}</p>
      </div>
      <span
        className={`inline-flex shrink-0 items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ring-1 ring-inset ${badgeClasses[rowStatus.tone]}`}
      >
        <span className={`h-1.5 w-1.5 rounded-full ${dotClasses[rowStatus.tone]}`} aria-hidden="true" />
        {rowStatus.value}
      </span>
    </li>
  );
}

export function SystemStatusCard() {
  const { health, readiness, refetch } = useSystemStatus();
  const checks = readiness.data?.checks;

  const api = health.isPending
    ? status('pending', 'Checking…')
    : health.isError
      ? status('error', 'Unreachable')
      : status('ok', 'Operational');

  const database = readiness.isPending
    ? status('pending', 'Unknown')
    : checks?.database === 'ok'
      ? status('ok', 'Connected')
      : status('error', 'Unavailable');

  const postgis = readiness.isPending
    ? status('pending', 'Unknown')
    : checks?.postgis === 'ok'
      ? status('ok', `Enabled · v${checks.postgis_version ?? 'unknown'}`)
      : status('error', 'Not available');

  const isFetching = health.isFetching || readiness.isFetching;

  return (
    <section
      aria-labelledby="system-status-title"
      className="rounded-xl border border-slate-200 bg-white shadow-sm"
    >
      <div className="flex items-center justify-between gap-4 border-b border-slate-200 px-5 py-4">
        <div>
          <h2 id="system-status-title" className="text-base font-semibold text-slate-900">
            System status
          </h2>
          <p className="mt-0.5 text-xs text-slate-500">
            Live checks against the API, database and PostGIS. Refreshes every 30 seconds.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void refetch()}
          disabled={isFetching}
          className="shrink-0 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {isFetching ? 'Refreshing…' : 'Refresh'}
        </button>
      </div>

      <ul className="divide-y divide-slate-100 px-5">
        <StatusRow
          label="API"
          description="FastAPI service (/health)"
          status={api}
        />
        <StatusRow
          label="Database"
          description="PostgreSQL connection (SELECT 1)"
          status={database}
        />
        <StatusRow
          label="PostGIS"
          description="Spatial extension (postgis_lib_version)"
          status={postgis}
        />
      </ul>
    </section>
  );
}
