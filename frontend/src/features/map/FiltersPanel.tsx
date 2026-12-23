import { SEVERITIES, STATUS_OPTIONS } from '../reports/labels';
import type {
  ReportCategory,
  Severity,
  VerificationStatus,
} from '../reports/types';
import { categoryFilterLabel, orderCategories } from './config';

type FiltersPanelProps = {
  categories: ReportCategory[];
  categoriesLoading: boolean;
  categoriesError: boolean;
  categoryId: string;
  onCategoryChange: (value: string) => void;
  severity: '' | Severity;
  onSeverityChange: (value: '' | Severity) => void;
  status: '' | VerificationStatus;
  onStatusChange: (value: '' | VerificationStatus) => void;
  activeOnly: boolean;
  onActiveOnlyChange: (value: boolean) => void;
  onClear: () => void;
  hasActiveFilters: boolean;
};

export function FiltersPanel({
  categories,
  categoriesLoading,
  categoriesError,
  categoryId,
  onCategoryChange,
  severity,
  onSeverityChange,
  status,
  onStatusChange,
  activeOnly,
  onActiveOnlyChange,
  onClear,
  hasActiveFilters,
}: FiltersPanelProps) {
  const ordered = orderCategories(categories);
  const inactiveStatusSelected = status === 'rejected' || status === 'expired';

  return (
    <section
      aria-label="Map filters"
      className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm"
    >
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-sm font-semibold text-slate-900">Filters</h2>
        <button
          type="button"
          onClick={onClear}
          disabled={!hasActiveFilters}
          className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500 disabled:cursor-not-allowed disabled:opacity-50"
        >
          Clear filters
        </button>
      </div>

      <div className="mt-3 space-y-3">
        <div>
          <label
            htmlFor="map-category-filter"
            className="block text-xs font-medium text-slate-600"
          >
            Category
          </label>
          <select
            id="map-category-filter"
            value={categoryId}
            onChange={(event) => onCategoryChange(event.target.value)}
            className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm text-slate-900 shadow-sm focus:border-sky-500 focus:outline-none focus:ring-2 focus:ring-sky-200"
          >
            <option value="">
              {categoriesLoading ? 'Loading categories…' : 'All categories'}
            </option>
            {ordered.map((category) => (
              <option key={category.id} value={category.id}>
                {categoryFilterLabel(category.name)}
              </option>
            ))}
          </select>
          {categoriesError && (
            <p role="alert" className="mt-1 text-xs text-red-600">
              Could not load categories. Try again later.
            </p>
          )}
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div>
            <label
              htmlFor="map-severity-filter"
              className="block text-xs font-medium text-slate-600"
            >
              Severity
            </label>
            <select
              id="map-severity-filter"
              value={severity}
              onChange={(event) =>
                onSeverityChange(event.target.value as '' | Severity)
              }
              className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm text-slate-900 shadow-sm focus:border-sky-500 focus:outline-none focus:ring-2 focus:ring-sky-200"
            >
              <option value="">All severities</option>
              {SEVERITIES.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="map-status-filter"
              className="block text-xs font-medium text-slate-600"
            >
              Verification status
            </label>
            <select
              id="map-status-filter"
              value={status}
              onChange={(event) =>
                onStatusChange(
                  event.target.value as '' | VerificationStatus,
                )
              }
              className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm text-slate-900 shadow-sm focus:border-sky-500 focus:outline-none focus:ring-2 focus:ring-sky-200"
            >
              <option value="">All statuses</option>
              {STATUS_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </div>
        </div>

        <label className="flex items-start gap-2 text-sm text-slate-700">
          <input
            type="checkbox"
            checked={activeOnly}
            disabled={inactiveStatusSelected}
            onChange={(event) => onActiveOnlyChange(event.target.checked)}
            className="mt-0.5 h-4 w-4 rounded border-slate-300 text-sky-600 focus:ring-sky-500 disabled:opacity-50"
          />
          <span>
            Active reports only
            <span className="block text-xs text-slate-500">
              Pending and verified reports. Rejected and expired reports are
              never active obstructions.
            </span>
          </span>
        </label>
      </div>
    </section>
  );
}
