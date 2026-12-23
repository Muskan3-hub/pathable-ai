import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';
import { Link, useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { Alert } from '../../components/Alert';
import { FormField } from '../../components/FormField';
import { getApiErrorMessage } from '../auth/api';
import { useAuth } from '../auth/AuthContext';
import { AiCapabilitiesPanel } from './AiCapabilitiesPanel';
import { CommunityVerificationPanel } from './CommunityVerificationPanel';
import {
  analyzeReportImage,
  deleteReport,
  fetchCategories,
  fetchReport,
  imageAbsoluteUrl,
  updateReport,
} from './api';
import { ReportImageCard } from './ReportImageCard';
import {
  SEVERITIES,
  formatDateTime,
  severityClass,
  severityLabel,
  statusClass,
  statusLabel,
} from './labels';
import type { Report, Severity } from './types';

type EditErrors = {
  category?: string;
  description?: string;
  severity?: string;
  latitude?: string;
  longitude?: string;
};

type EditReportFormProps = {
  report: Report;
  onSaved: (report: Report) => void;
  onCancel: () => void;
};

function EditReportForm({ report, onSaved, onCancel }: EditReportFormProps) {
  const categoriesQuery = useQuery({
    queryKey: ['categories'],
    queryFn: fetchCategories,
    staleTime: 5 * 60_000,
  });

  const [categoryId, setCategoryId] = useState(report.category.id);
  const [description, setDescription] = useState(report.description);
  const [severity, setSeverity] = useState<Severity>(report.severity);
  const [latitudeText, setLatitudeText] = useState(report.latitude.toFixed(6));
  const [longitudeText, setLongitudeText] = useState(report.longitude.toFixed(6));
  const [errors, setErrors] = useState<EditErrors>({});
  const [formError, setFormError] = useState<string | null>(null);

  const saveMutation = useMutation({
    mutationFn: () => {
      const latitude = Number(latitudeText);
      const longitude = Number(longitudeText);
      const payload: {
        category_id?: string;
        description?: string;
        severity?: Severity;
        latitude?: number;
        longitude?: number;
      } = {};
      if (categoryId !== report.category.id) payload.category_id = categoryId;
      if (description.trim() !== report.description) payload.description = description.trim();
      if (severity !== report.severity) payload.severity = severity;
      if (latitude !== report.latitude) payload.latitude = latitude;
      if (longitude !== report.longitude) payload.longitude = longitude;
      if (Object.keys(payload).length === 0) {
        return Promise.resolve(report);
      }
      return updateReport(report.id, payload);
    },
    onSuccess: (updated) => onSaved(updated),
    onError: (error) => {
      setFormError(getApiErrorMessage(error, 'Could not update the report. Try again.'));
    },
  });

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError(null);
    const nextErrors: EditErrors = {};
    if (!categoryId) nextErrors.category = 'Select a category.';
    if (description.trim().length < 5) {
      nextErrors.description = 'Describe the obstruction in at least 5 characters.';
    } else if (description.trim().length > 2000) {
      nextErrors.description = 'Keep the description under 2000 characters.';
    }
    if (!severity) nextErrors.severity = 'Select a severity.';
    const latitude = Number(latitudeText);
    if (latitudeText.trim() === '' || Number.isNaN(latitude)) {
      nextErrors.latitude = 'Latitude is required.';
    } else if (latitude < -90 || latitude > 90) {
      nextErrors.latitude = 'Latitude must be between -90 and 90.';
    }
    const longitude = Number(longitudeText);
    if (longitudeText.trim() === '' || Number.isNaN(longitude)) {
      nextErrors.longitude = 'Longitude is required.';
    } else if (longitude < -180 || longitude > 180) {
      nextErrors.longitude = 'Longitude must be between -180 and 180.';
    }
    setErrors(nextErrors);
    if (Object.keys(nextErrors).length > 0) {
      return;
    }
    saveMutation.mutate();
  }

  return (
    <form
      onSubmit={handleSubmit}
      noValidate
      className="space-y-4 rounded-xl border border-sky-200 bg-white p-5 shadow-sm sm:p-6"
    >
      <h2 className="text-base font-semibold text-slate-900">Edit report</h2>
      {formError && <Alert>{formError}</Alert>}

      <div>
        <label htmlFor="edit-category" className="block text-sm font-medium text-slate-700">
          Category
        </label>
        <select
          id="edit-category"
          value={categoryId}
          onChange={(event) => setCategoryId(event.target.value)}
          aria-invalid={errors.category ? true : undefined}
          className="mt-1.5 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-sky-500 focus:outline-none focus:ring-2 focus:ring-sky-200"
        >
          <option value="">Select a category</option>
          {(categoriesQuery.data ?? [report.category]).map((category) => (
            <option key={category.id} value={category.id}>
              {category.name}
            </option>
          ))}
        </select>
        {errors.category && (
          <p role="alert" className="mt-1.5 text-xs font-medium text-red-600">
            {errors.category}
          </p>
        )}
      </div>

      <div>
        <label htmlFor="edit-description" className="block text-sm font-medium text-slate-700">
          Description
        </label>
        <textarea
          id="edit-description"
          rows={4}
          value={description}
          onChange={(event) => setDescription(event.target.value)}
          aria-invalid={errors.description ? true : undefined}
          className={`mt-1.5 block w-full rounded-lg border bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:outline-none focus:ring-2 ${
            errors.description
              ? 'border-red-400 focus:border-red-500 focus:ring-red-200'
              : 'border-slate-300 focus:border-sky-500 focus:ring-sky-200'
          }`}
        />
        {errors.description && (
          <p role="alert" className="mt-1.5 text-xs font-medium text-red-600">
            {errors.description}
          </p>
        )}
      </div>

      <div>
        <label htmlFor="edit-severity" className="block text-sm font-medium text-slate-700">
          Severity
        </label>
        <select
          id="edit-severity"
          value={severity}
          onChange={(event) => setSeverity(event.target.value as Severity)}
          aria-invalid={errors.severity ? true : undefined}
          className="mt-1.5 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-sky-500 focus:outline-none focus:ring-2 focus:ring-sky-200"
        >
          {SEVERITIES.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
        {errors.severity && (
          <p role="alert" className="mt-1.5 text-xs font-medium text-red-600">
            {errors.severity}
          </p>
        )}
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <FormField
          label="Latitude"
          type="text"
          inputMode="decimal"
          value={latitudeText}
          onChange={(event) => setLatitudeText(event.target.value)}
          error={errors.latitude}
        />
        <FormField
          label="Longitude"
          type="text"
          inputMode="decimal"
          value={longitudeText}
          onChange={(event) => setLongitudeText(event.target.value)}
          error={errors.longitude}
        />
      </div>

      <div className="flex flex-wrap gap-2">
        <button
          type="submit"
          disabled={saveMutation.isPending}
          className="rounded-lg bg-sky-600 px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-sky-500 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-600 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {saveMutation.isPending ? 'Saving…' : 'Save changes'}
        </button>
        <button
          type="button"
          onClick={onCancel}
          disabled={saveMutation.isPending}
          className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500 disabled:cursor-not-allowed disabled:opacity-60"
        >
          Cancel
        </button>
      </div>
    </form>
  );
}

export function ReportDetailsPage() {
  const { reportId } = useParams();
  const navigate = useNavigate();
  const location = useLocation();
  const queryClient = useQueryClient();
  const { user } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();

  const notice = (location.state as { notice?: string } | null)?.notice ?? null;
  const [editing, setEditing] = useState(searchParams.get('edit') === '1');
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [analyzeError, setAnalyzeError] = useState<string | null>(null);

  const reportQuery = useQuery({
    queryKey: ['reports', 'detail', reportId],
    queryFn: () => fetchReport(reportId ?? ''),
    enabled: Boolean(reportId),
  });

  const deleteMutation = useMutation({
    mutationFn: () => deleteReport(reportId ?? ''),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['reports'] });
      navigate('/reports/mine', {
        replace: true,
        state: { notice: 'Report deleted.' },
      });
    },
    onError: (error) => {
      setDeleteError(getApiErrorMessage(error, 'Could not delete the report. Try again.'));
    },
  });

  const analyzeMutation = useMutation({
    mutationFn: (imageId: string) => analyzeReportImage(reportId ?? '', imageId),
    onSuccess: async () => {
      setAnalyzeError(null);
      await queryClient.invalidateQueries({ queryKey: ['reports'] });
    },
    onError: (error) => {
      setAnalyzeError(
        getApiErrorMessage(error, 'Could not analyze this image. Try again.'),
      );
    },
  });

  if (reportQuery.isPending) {
    return (
      <div className="mx-auto max-w-3xl">
        <p role="status" className="text-sm text-slate-600">
          Loading report…
        </p>
      </div>
    );
  }

  if (reportQuery.isError || !reportQuery.data) {
    return (
      <div className="mx-auto max-w-3xl space-y-4">
        <Alert>
          {getApiErrorMessage(reportQuery.error, 'Report not found.')}
        </Alert>
        <Link
          to="/reports/mine"
          className="inline-block text-sm font-medium text-sky-700 hover:text-sky-600 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500"
        >
          Back to My reports
        </Link>
      </div>
    );
  }

  const report = reportQuery.data;
  const isOwner = Boolean(user && user.id === report.reporter.id);

  function closeEditing() {
    setEditing(false);
    if (searchParams.get('edit')) {
      setSearchParams({}, { replace: true });
    }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <Link
          to="/reports/mine"
          className="text-sm font-medium text-sky-700 hover:text-sky-600 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500"
        >
          ← Back to My reports
        </Link>
        <div className="mt-3 flex flex-wrap items-start justify-between gap-3">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
              Report details
            </h1>
            <p className="mt-1 text-sm text-slate-600">{report.category.name}</p>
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
      </div>

      {notice && <Alert tone="success">{notice}</Alert>}

      {isOwner && !editing && (
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => setEditing(true)}
            className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500"
          >
            Edit report
          </button>
          <button
            type="button"
            onClick={() => {
              setDeleteError(null);
              setConfirmingDelete(true);
            }}
            className="rounded-lg border border-red-300 bg-white px-4 py-2 text-sm font-medium text-red-700 transition-colors hover:bg-red-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-red-500"
          >
            Delete report
          </button>
        </div>
      )}

      {isOwner && confirmingDelete && (
        <div
          role="group"
          aria-label="Confirm delete report"
          className="rounded-xl border border-red-200 bg-red-50 p-4"
        >
          <p className="text-sm font-medium text-red-800">
            Delete this report? Its images, votes and verifications will be removed.
            This action cannot be undone.
          </p>
          {deleteError && (
            <div className="mt-3">
              <Alert>{deleteError}</Alert>
            </div>
          )}
          <div className="mt-3 flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => deleteMutation.mutate()}
              disabled={deleteMutation.isPending}
              className="rounded-lg bg-red-600 px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-red-500 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-red-600 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {deleteMutation.isPending ? 'Deleting…' : 'Confirm delete'}
            </button>
            <button
              type="button"
              onClick={() => setConfirmingDelete(false)}
              disabled={deleteMutation.isPending}
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500 disabled:cursor-not-allowed disabled:opacity-60"
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      {isOwner && editing && (
        <EditReportForm
          report={report}
          onCancel={closeEditing}
          onSaved={(updated) => {
            queryClient.setQueryData(['reports', 'detail', report.id], updated);
            void queryClient.invalidateQueries({ queryKey: ['reports'] });
            closeEditing();
          }}
        />
      )}

      <CommunityVerificationPanel report={report} />

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
        <h2 className="text-base font-semibold text-slate-900">Description</h2>
        <p className="mt-2 whitespace-pre-line text-sm text-slate-700">
          {report.description}
        </p>
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
        <h2 className="text-base font-semibold text-slate-900">Location and details</h2>
        <dl className="mt-4 grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
          <div>
            <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">
              Latitude
            </dt>
            <dd className="mt-0.5 font-mono text-slate-900">
              {report.latitude.toFixed(6)}
            </dd>
          </div>
          <div>
            <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">
              Longitude
            </dt>
            <dd className="mt-0.5 font-mono text-slate-900">
              {report.longitude.toFixed(6)}
            </dd>
          </div>
          <div>
            <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">
              Reported by
            </dt>
            <dd className="mt-0.5 text-slate-900">{report.reporter.full_name}</dd>
          </div>
          <div>
            <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">
              Verification status
            </dt>
            <dd className="mt-0.5 text-slate-900">
              {statusLabel(report.verification_status)}
            </dd>
          </div>
          <div>
            <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">
              Reported at
            </dt>
            <dd className="mt-0.5 text-slate-900">{formatDateTime(report.created_at)}</dd>
          </div>
          <div>
            <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">
              Last updated
            </dt>
            <dd className="mt-0.5 text-slate-900">{formatDateTime(report.updated_at)}</dd>
          </div>
          <div>
            <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">
              Expires
            </dt>
            <dd className="mt-0.5 text-slate-900">
              {report.expires_at ? formatDateTime(report.expires_at) : 'No expiry'}
            </dd>
          </div>
        </dl>
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
        <h2 className="text-base font-semibold text-slate-900">Photographs</h2>
        <p className="mt-0.5 text-xs text-slate-500">
          AI results are hints, not proof. Always check a result against the photo.
        </p>
        {analyzeError && (
          <div className="mt-3">
            <Alert>{analyzeError}</Alert>
          </div>
        )}
        {report.images.length === 0 ? (
          <p className="mt-2 text-sm text-slate-500">No images were uploaded.</p>
        ) : (
          <ul className="mt-4 grid gap-4 sm:grid-cols-2">
            {report.images.map((image, index) => (
              <ReportImageCard
                key={image.id}
                image={image}
                index={index}
                imageUrl={imageAbsoluteUrl(image.url)}
                isOwner={isOwner}
                analyzing={
                  analyzeMutation.isPending &&
                  analyzeMutation.variables === image.id
                }
                onAnalyze={(imageId) => {
                  setAnalyzeError(null);
                  analyzeMutation.mutate(imageId);
                }}
              />
            ))}
          </ul>
        )}
        <div className="mt-5">
          <AiCapabilitiesPanel />
        </div>
      </section>
    </div>
  );
}
