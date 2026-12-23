import { useQuery } from '@tanstack/react-query';
import { useEffect, useState, type FormEvent } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { Alert } from '../../components/Alert';
import { FormField } from '../../components/FormField';
import { getApiErrorMessage } from '../auth/api';
import {
  createReport,
  fetchCategories,
  fetchDuplicateReports,
  uploadReportImages,
} from './api';
import { ImageUploadField } from './ImageUploadField';
import {
  SEVERITIES,
  formatAge,
  statusClass,
  statusLabel,
} from './labels';
import { formatDistance } from '../map/markers';
import type { Severity } from './types';
import { useGeolocation } from './useGeolocation';
import { searchLocations } from '../map/api';
import type { GeocodeResult } from '../map/types';

type FieldErrors = {
  category?: string;
  description?: string;
  severity?: string;
  latitude?: string;
  longitude?: string;
};

function initialCoordinate(
  raw: string | null,
  min: number,
  max: number,
): string {
  if (raw === null || raw.trim() === '') {
    return '';
  }
  const value = Number(raw);
  if (!Number.isFinite(value) || value < min || value > max) {
    return '';
  }
  return value.toFixed(6);
}

export function ReportFormPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const categoriesQuery = useQuery({
    queryKey: ['categories'],
    queryFn: fetchCategories,
    staleTime: 5 * 60_000,
  });

  const [categoryId, setCategoryId] = useState('');
  const [description, setDescription] = useState('');
  const [severity, setSeverity] = useState<Severity | ''>('');
  const [placeName, setPlaceName] = useState('');
  const [resolvingPlace, setResolvingPlace] = useState(false);
  const [placeError, setPlaceError] = useState<string | null>(null);
  const [latitudeText, setLatitudeText] = useState(() =>
    initialCoordinate(searchParams.get('lat'), -90, 90),
  );
  const [longitudeText, setLongitudeText] = useState(() =>
    initialCoordinate(searchParams.get('lon'), -180, 180),
  );
  const selectedFromMap =
    initialCoordinate(searchParams.get('lat'), -90, 90) !== '' &&
    initialCoordinate(searchParams.get('lon'), -180, 180) !== '';
  const [files, setFiles] = useState<File[]>([]);
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [debouncedLocation, setDebouncedLocation] = useState({
    categoryId: '',
    latitudeText: '',
    longitudeText: '',
  });

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedLocation({ categoryId, latitudeText, longitudeText });
    }, 350);
    return () => clearTimeout(timer);
  }, [categoryId, latitudeText, longitudeText]);

  const debouncedLat = Number(debouncedLocation.latitudeText);
  const debouncedLon = Number(debouncedLocation.longitudeText);
  const duplicateCheckReady =
    debouncedLocation.categoryId !== '' &&
    debouncedLocation.latitudeText.trim() !== '' &&
    debouncedLocation.longitudeText.trim() !== '' &&
    Number.isFinite(debouncedLat) &&
    Number.isFinite(debouncedLon) &&
    debouncedLat >= -90 &&
    debouncedLat <= 90 &&
    debouncedLon >= -180 &&
    debouncedLon <= 180;

  const duplicatesQuery = useQuery({
    queryKey: [
      'reports',
      'duplicates',
      debouncedLocation.categoryId,
      debouncedLat,
      debouncedLon,
    ],
    queryFn: () =>
      fetchDuplicateReports({
        category_id: debouncedLocation.categoryId,
        latitude: debouncedLat,
        longitude: debouncedLon,
      }),
    enabled: duplicateCheckReady,
    staleTime: 10_000,
    retry: false,
  });
  const duplicateItems = duplicatesQuery.data?.items ?? [];

  const geolocation = useGeolocation((latitude, longitude) => {
    setLatitudeText(latitude.toFixed(6));
    setLongitudeText(longitude.toFixed(6));
    setFieldErrors((errors) => ({
      ...errors,
      latitude: undefined,
      longitude: undefined,
    }));
  });

  async function resolvePlaceName(): Promise<{
    latitude: number;
    longitude: number;
  } | null> {
    const cleaned = placeName.trim();
    if (cleaned.length === 0) {
      setPlaceError('Enter a place name or address.');
      return null;
    }
    setResolvingPlace(true);
    setPlaceError(null);
    try {
      const response = await searchLocations(cleaned, 1);
      if (response.results.length === 0) {
        setPlaceError('Location not found. Try a different place name.');
        return null;
      }
      const result: GeocodeResult = response.results[0];
      setLatitudeText(result.latitude.toFixed(6));
      setLongitudeText(result.longitude.toFixed(6));
      setFieldErrors((errors) => ({
        ...errors,
        latitude: undefined,
        longitude: undefined,
      }));
      return { latitude: result.latitude, longitude: result.longitude };
    } catch (resolveError) {
      setPlaceError(
        getApiErrorMessage(resolveError, 'Could not resolve the location. Try again.'),
      );
      return null;
    } finally {
      setResolvingPlace(false);
    }
  }

  function validate(): {
    errors: FieldErrors;
    latitude: number;
    longitude: number;
    hasCoords: boolean;
  } {
    const errors: FieldErrors = {};
    if (!categoryId) {
      errors.category = 'Select a category.';
    }
    const cleanDescription = description.trim();
    if (cleanDescription.length < 5) {
      errors.description = 'Describe the obstruction in at least 5 characters.';
    } else if (cleanDescription.length > 2000) {
      errors.description = 'Keep the description under 2000 characters.';
    }
    if (!severity) {
      errors.severity = 'Select a severity.';
    }

    const hasCoords =
      latitudeText.trim() !== '' || longitudeText.trim() !== '';
    const latitude = Number(latitudeText);
    if (hasCoords) {
      if (latitudeText.trim() === '' || Number.isNaN(latitude)) {
        errors.latitude = 'Latitude is required.';
      } else if (latitude < -90 || latitude > 90) {
        errors.latitude = 'Latitude must be between -90 and 90.';
      }
    } else if (placeName.trim() === '') {
      errors.latitude = 'Latitude is required.';
    }

    const longitude = Number(longitudeText);
    if (hasCoords) {
      if (longitudeText.trim() === '' || Number.isNaN(longitude)) {
        errors.longitude = 'Longitude is required.';
      } else if (longitude < -180 || longitude > 180) {
        errors.longitude = 'Longitude must be between -180 and 180.';
      }
    } else if (placeName.trim() === '') {
      errors.longitude = 'Longitude is required.';
    }

    return { errors, latitude, longitude, hasCoords };
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError(null);
    const { errors, latitude, longitude, hasCoords } = validate();
    setFieldErrors(errors);
    if (Object.keys(errors).length > 0 || !severity) {
      return;
    }

    let finalLatitude = latitude;
    let finalLongitude = longitude;
    if (!hasCoords) {
      const resolved = await resolvePlaceName();
      if (!resolved) {
        return;
      }
      finalLatitude = resolved.latitude;
      finalLongitude = resolved.longitude;
    }

    setSubmitting(true);
    setUploading(false);
    setUploadProgress(0);
    try {
      const report = await createReport({
        category_id: categoryId,
        description: description.trim(),
        latitude: finalLatitude,
        longitude: finalLongitude,
        severity,
      });
      if (files.length > 0) {
        setUploading(true);
        try {
          await uploadReportImages(report.id, files, setUploadProgress);
        } catch (uploadError) {
          navigate(`/reports/${report.id}`, {
            replace: true,
            state: {
              notice:
                'Report saved, but the images could not be uploaded: ' +
                getApiErrorMessage(uploadError, 'upload failed.'),
            },
          });
          return;
        }
      }
      navigate(`/reports/${report.id}`, {
        replace: true,
        state: { notice: 'Report submitted. Its status is pending verification.' },
      });
    } catch (error) {
      setFormError(getApiErrorMessage(error, 'Could not submit the report. Try again.'));
      setSubmitting(false);
      setUploading(false);
    }
  }

  const submitLabel = uploading
    ? `Uploading images… ${uploadProgress}%`
    : submitting
      ? 'Submitting…'
      : 'Submit report';

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
          Report an obstruction
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Tell us about a barrier on a walking route. New reports start as pending.
        </p>
      </div>

      <form
        onSubmit={(event) => void handleSubmit(event)}
        noValidate
        className="space-y-6"
      >
        {formError && <Alert>{formError}</Alert>}

        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
          <h2 className="text-base font-semibold text-slate-900">Obstruction details</h2>
          <div className="mt-5 space-y-4">
            <div>
              <label
                htmlFor="report-category"
                className="block text-sm font-medium text-slate-700"
              >
                Category
              </label>
              <select
                id="report-category"
                name="category_id"
                value={categoryId}
                onChange={(event) => setCategoryId(event.target.value)}
                aria-invalid={fieldErrors.category ? true : undefined}
                aria-describedby={fieldErrors.category ? 'report-category-error' : undefined}
                className={`mt-1.5 block w-full rounded-lg border bg-white px-3 py-2 text-sm text-slate-900 shadow-sm transition-colors focus:outline-none focus:ring-2 ${
                  fieldErrors.category
                    ? 'border-red-400 focus:border-red-500 focus:ring-red-200'
                    : 'border-slate-300 focus:border-sky-500 focus:ring-sky-200'
                }`}
              >
                <option value="">
                  {categoriesQuery.isPending ? 'Loading categories…' : 'Select a category'}
                </option>
                {(categoriesQuery.data ?? []).map((category) => (
                  <option key={category.id} value={category.id}>
                    {category.name}
                  </option>
                ))}
              </select>
              {categoriesQuery.isError && (
                <p role="alert" className="mt-1.5 text-xs font-medium text-red-600">
                  Could not load categories. Try again later.
                </p>
              )}
              {fieldErrors.category && (
                <p
                  id="report-category-error"
                  role="alert"
                  className="mt-1.5 text-xs font-medium text-red-600"
                >
                  {fieldErrors.category}
                </p>
              )}
            </div>

            <div>
              <label
                htmlFor="report-description"
                className="block text-sm font-medium text-slate-700"
              >
                Description
              </label>
              <textarea
                id="report-description"
                name="description"
                rows={4}
                value={description}
                onChange={(event) => setDescription(event.target.value)}
                aria-invalid={fieldErrors.description ? true : undefined}
                aria-describedby={
                  fieldErrors.description ? 'report-description-error' : undefined
                }
                placeholder="What is in the way, and where?"
                className={`mt-1.5 block w-full rounded-lg border bg-white px-3 py-2 text-sm text-slate-900 shadow-sm transition-colors placeholder:text-slate-400 focus:outline-none focus:ring-2 ${
                  fieldErrors.description
                    ? 'border-red-400 focus:border-red-500 focus:ring-red-200'
                    : 'border-slate-300 focus:border-sky-500 focus:ring-sky-200'
                }`}
              />
              {fieldErrors.description && (
                <p
                  id="report-description-error"
                  role="alert"
                  className="mt-1.5 text-xs font-medium text-red-600"
                >
                  {fieldErrors.description}
                </p>
              )}
            </div>

            <fieldset
              aria-describedby={fieldErrors.severity ? 'report-severity-error' : undefined}
            >
              <legend className="block text-sm font-medium text-slate-700">Severity</legend>
              <div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-4">
                {SEVERITIES.map((option) => (
                  <label
                    key={option.value}
                    className={`flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-2 text-sm font-medium transition-colors focus-within:ring-2 focus-within:ring-sky-200 ${
                      severity === option.value
                        ? 'border-sky-500 bg-sky-50 text-sky-800'
                        : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-50'
                    }`}
                  >
                    <input
                      type="radio"
                      name="severity"
                      value={option.value}
                      checked={severity === option.value}
                      onChange={() => setSeverity(option.value)}
                      className="h-4 w-4 border-slate-300 text-sky-600 focus:ring-sky-500"
                    />
                    {option.label}
                  </label>
                ))}
              </div>
              {fieldErrors.severity && (
                <p
                  id="report-severity-error"
                  role="alert"
                  className="mt-1.5 text-xs font-medium text-red-600"
                >
                  {fieldErrors.severity}
                </p>
              )}
            </fieldset>
          </div>
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-slate-900">Location</h2>
              <p className="mt-0.5 text-xs text-slate-500">
                Use your current position, or enter the coordinates by hand.
              </p>
              {selectedFromMap && (
                <p className="mt-1 text-xs font-medium text-sky-700">
                  Coordinates were filled from the map. Check or adjust them
                  before you submit.
                </p>
              )}
            </div>
            <button
              type="button"
              onClick={geolocation.locate}
              disabled={geolocation.status === 'locating' || submitting}
              className="rounded-lg border border-sky-600 bg-white px-3 py-2 text-sm font-semibold text-sky-700 transition-colors hover:bg-sky-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {geolocation.status === 'locating' ? 'Locating…' : 'Use my location'}
            </button>
          </div>

          <div className="mt-4 space-y-3">
            {geolocation.status === 'success' && (
              <Alert tone="success">
                Location captured
                {geolocation.accuracy !== null
                  ? ` (accuracy about ${Math.round(geolocation.accuracy)} m)`
                  : ''}
                .
              </Alert>
            )}
            {geolocation.status === 'error' && geolocation.error && (
              <Alert>{geolocation.error}</Alert>
            )}
          </div>

          <div className="mt-4">
            <label
              htmlFor="report-place"
              className="block text-sm font-medium text-slate-700"
            >
              Place name or address
            </label>
            <div className="mt-1.5 flex gap-2">
              <input
                id="report-place"
                type="text"
                value={placeName}
                onChange={(event) => {
                  setPlaceName(event.target.value);
                  setPlaceError(null);
                }}
                placeholder="e.g. Connaught Place, New Delhi"
                className="min-w-0 flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm placeholder:text-slate-400 focus:border-sky-500 focus:outline-none focus:ring-2 focus:ring-sky-200"
              />
              <button
                type="button"
                onClick={() => void resolvePlaceName()}
                disabled={resolvingPlace || submitting}
                className="shrink-0 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700 transition-colors hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {resolvingPlace ? 'Resolving…' : 'Resolve location'}
              </button>
            </div>
            {placeError && (
              <p role="alert" className="mt-1.5 text-xs font-medium text-red-600">
                {placeError}
              </p>
            )}
            <p className="mt-1.5 text-xs text-slate-500">
              Enter a place name or address, or use latitude and longitude below.
            </p>
          </div>

          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <FormField
              label="Latitude"
              type="text"
              inputMode="decimal"
              name="latitude"
              value={latitudeText}
              onChange={(event) => setLatitudeText(event.target.value)}
              error={fieldErrors.latitude}
              placeholder="e.g. 52.370216"
            />
            <FormField
              label="Longitude"
              type="text"
              inputMode="decimal"
              name="longitude"
              value={longitudeText}
              onChange={(event) => setLongitudeText(event.target.value)}
              error={fieldErrors.longitude}
              placeholder="e.g. 4.895168"
            />
          </div>
          <p className="mt-2 text-xs text-slate-500">
            Latitude range: -90 to 90. Longitude range: -180 to 180.
          </p>
        </section>

        {duplicateItems.length > 0 && (
          <section
            aria-label="Possible duplicate reports"
            className="rounded-xl border border-amber-300 bg-amber-50 p-5 shadow-sm sm:p-6"
          >
            <h2 className="text-base font-semibold text-amber-950">
              Possible duplicate reports
            </h2>
            <p className="mt-1 text-xs text-amber-900">
              These nearby reports look similar. Inspect them before you submit.
              Nothing is merged or blocked.
            </p>
            <ul className="mt-3 space-y-2">
              {duplicateItems.map((item) => (
                <li
                  key={item.id}
                  className="rounded-lg border border-amber-200 bg-white p-3 text-xs text-slate-700"
                >
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="font-semibold text-slate-900">
                      {item.category.name}
                    </span>
                    <span
                      className={`inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-medium ring-1 ring-inset ${statusClass(item.verification_status)}`}
                    >
                      {statusLabel(item.verification_status)}
                    </span>
                    <span className="text-slate-500">
                      {formatDistance(item.distance_m)} away ·{' '}
                      {formatAge(item.created_at)}
                    </span>
                  </div>
                  <p className="mt-1 whitespace-pre-line text-slate-700">
                    {item.description}
                  </p>
                  <a
                    href={`/reports/${item.id}`}
                    target="_blank"
                    rel="noreferrer"
                    className="mt-1.5 inline-block font-semibold text-sky-700 underline hover:text-sky-600"
                  >
                    Inspect existing report
                  </a>
                </li>
              ))}
            </ul>
          </section>
        )}
        {duplicatesQuery.isError && (
          <p role="status" className="text-xs text-slate-500">
            Duplicate check is not available now. You can still submit your report.
          </p>
        )}

        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
          <h2 className="text-base font-semibold text-slate-900">Photographs</h2>
          <div className="mt-4">
            <ImageUploadField files={files} onChange={setFiles} disabled={submitting} />
          </div>
        </section>

        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-end">
          {uploading && (
            <div className="flex-1" role="status" aria-live="polite">
              <progress
                value={uploadProgress}
                max={100}
                aria-label="Image upload progress"
                className="h-2 w-full"
              />
            </div>
          )}
          <button
            type="submit"
            disabled={submitting}
            className="rounded-lg bg-sky-600 px-5 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-sky-500 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-600 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {submitLabel}
          </button>
        </div>
      </form>
    </div>
  );
}
