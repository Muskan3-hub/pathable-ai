import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { Alert } from '../../components/Alert';
import { getApiErrorMessage } from '../auth/api';
import { fetchAccessibilityArea, fetchAccessibilityAssess } from './api';
import { searchLocations } from '../map/api';
import type { GeocodeResult } from '../map/types';
import type { AccessibilityAssessment } from './types';

function scoreColor(score: number | null): string {
  if (score === null) return 'text-slate-500';
  if (score >= 80) return 'text-emerald-600';
  if (score >= 60) return 'text-amber-600';
  if (score >= 40) return 'text-orange-600';
  return 'text-red-600';
}

function ScoreCard({ assessment }: { assessment: AccessibilityAssessment }) {
  return (
    <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex items-baseline gap-3">
        <p className={`text-4xl font-bold ${scoreColor(assessment.accessibility_score)}`}>
          {assessment.accessibility_score === null
            ? '—'
            : assessment.accessibility_score}
        </p>
        <div>
          <p className="text-sm font-semibold text-slate-900">
            {assessment.classification}
          </p>
          <p className="text-xs text-slate-500">
            Confidence {assessment.confidence_score}/100 (
            {assessment.confidence_classification})
          </p>
        </div>
      </div>
      <p className="mt-2 text-sm text-slate-600">{assessment.explanation}</p>
      <dl className="mt-3 grid grid-cols-2 gap-2 text-xs text-slate-600 sm:grid-cols-4">
        <div>
          <dt className="font-medium text-slate-500">Verified</dt>
          <dd>{assessment.verified_obstruction_count}</dd>
        </div>
        <div>
          <dt className="font-medium text-slate-500">Pending</dt>
          <dd>{assessment.pending_obstruction_count}</dd>
        </div>
        <div>
          <dt className="font-medium text-slate-500">Total</dt>
          <dd>{assessment.total_obstruction_count}</dd>
        </div>
        <div>
          <dt className="font-medium text-slate-500">Evidence</dt>
          <dd>{assessment.evidence_count}</dd>
        </div>
      </dl>
      {assessment.unknown_factors.length > 0 && (
        <div className="mt-3 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
          <p className="font-semibold">Unknown or missing data</p>
          <ul className="mt-1 list-disc pl-4">
            {assessment.unknown_factors.map((factor, index) => (
              <li key={index}>{factor}</li>
            ))}
          </ul>
        </div>
      )}
      {assessment.last_updated && (
        <p className="mt-2 text-[11px] text-slate-500">
          Last updated: {new Date(assessment.last_updated).toLocaleString()}
        </p>
      )}
    </section>
  );
}

export function AccessibilityDashboardPage() {
  const [placeName, setPlaceName] = useState('');
  const [lat, setLat] = useState('');
  const [lon, setLon] = useState('');
  const [radius, setRadius] = useState('500');
  const [locationError, setLocationError] = useState<string | null>(null);
  const [resolvingPlace, setResolvingPlace] = useState(false);

  const areaQuery = useQuery({
    queryKey: ['accessibility', 'area', 'india'],
    queryFn: () =>
      fetchAccessibilityArea({
        min_lon: 68,
        min_lat: 6,
        max_lon: 97,
        max_lat: 37,
      }),
    staleTime: 60_000,
  });

  const [assessParams, setAssessParams] = useState<{
    latitude: number;
    longitude: number;
    radius_m: number;
  } | null>(null);

  const assessQuery = useQuery({
    queryKey: ['accessibility', 'assess', assessParams],
    queryFn: () =>
      fetchAccessibilityAssess(assessParams as {
        latitude: number;
        longitude: number;
        radius_m: number;
      }),
    enabled: assessParams !== null,
  });

  async function resolvePlaceName(): Promise<{
    latitude: number;
    longitude: number;
  } | null> {
    const cleaned = placeName.trim();
    if (cleaned.length === 0) {
      setLocationError('Enter a place name or address.');
      return null;
    }
    setResolvingPlace(true);
    setLocationError(null);
    try {
      const response = await searchLocations(cleaned, 1);
      if (response.results.length === 0) {
        setLocationError('Location not found. Try a different place name.');
        return null;
      }
      const result: GeocodeResult = response.results[0];
      setLat(result.latitude.toFixed(6));
      setLon(result.longitude.toFixed(6));
      return { latitude: result.latitude, longitude: result.longitude };
    } catch (resolveError) {
      setLocationError(
        getApiErrorMessage(resolveError, 'Could not resolve the location. Try again.'),
      );
      return null;
    } finally {
      setResolvingPlace(false);
    }
  }

  async function handleAssess() {
    setLocationError(null);
    const hasCoords = lat.trim() !== '' || lon.trim() !== '';
    let latitude: number;
    let longitude: number;
    if (hasCoords) {
      const la = Number(lat);
      const lo = Number(lon);
      if (!Number.isFinite(la) || la < -90 || la > 90) {
        setLocationError('Latitude must be between -90 and 90.');
        return;
      }
      if (!Number.isFinite(lo) || lo < -180 || lo > 180) {
        setLocationError('Longitude must be between -180 and 180.');
        return;
      }
      if (lat.trim() === '' || lon.trim() === '') {
        setLocationError('Enter both latitude and longitude.');
        return;
      }
      latitude = la;
      longitude = lo;
    } else if (placeName.trim() !== '') {
      const resolved = await resolvePlaceName();
      if (!resolved) return;
      latitude = resolved.latitude;
      longitude = resolved.longitude;
    } else {
      setLocationError('Enter a place name or coordinates.');
      return;
    }
    const ra = Number(radius);
    setAssessParams({ latitude, longitude, radius_m: ra || 500 });
  }

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
          Accessibility intelligence
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Indicative accessibility scores built from verified obstruction reports
          and OpenStreetMap data. Scores are not accessibility certifications.
        </p>
      </div>

      <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <h2 className="text-sm font-semibold text-slate-900">
          Area overview (India)
        </h2>
        {areaQuery.isPending && (
          <p className="mt-2 text-sm text-slate-500">Loading…</p>
        )}
        {areaQuery.isError && (
          <Alert>Could not load area accessibility data.</Alert>
        )}
        {areaQuery.data && <ScoreCard assessment={areaQuery.data} />}
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <h2 className="text-sm font-semibold text-slate-900">
          Assess a location
        </h2>
        <div className="mt-3 space-y-3">
          <div>
            <label className="block text-xs font-medium text-slate-600">
              Place name or address
            </label>
            <div className="mt-1 flex gap-2">
              <input
                value={placeName}
                onChange={(event) => {
                  setPlaceName(event.target.value);
                  setLocationError(null);
                }}
                placeholder="City, landmark or address"
                className="min-w-0 flex-1 rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm"
              />
              <button
                type="button"
                onClick={() => void resolvePlaceName()}
                disabled={resolvingPlace}
                className="shrink-0 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-semibold text-slate-700 transition-colors hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {resolvingPlace ? 'Resolving…' : 'Resolve'}
              </button>
            </div>
          </div>
          <div className="grid gap-3 sm:grid-cols-4">
            <div>
              <label className="block text-xs font-medium text-slate-600">
                Latitude
              </label>
              <input
                value={lat}
                onChange={(e) => setLat(e.target.value)}
                className="mt-1 block w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600">
                Longitude
              </label>
              <input
                value={lon}
                onChange={(e) => setLon(e.target.value)}
                className="mt-1 block w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600">
                Radius (m)
              </label>
              <input
                value={radius}
                onChange={(e) => setRadius(e.target.value)}
                className="mt-1 block w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm"
              />
            </div>
            <div className="flex items-end">
              <button
                type="button"
                onClick={() => void handleAssess()}
                className="w-full rounded-lg bg-sky-600 px-3 py-2 text-sm font-semibold text-white hover:bg-sky-500"
              >
                Assess
              </button>
            </div>
          </div>
          <p className="text-xs text-slate-500">
            Enter a place name or coordinates. Latitude: -90 to 90, Longitude: -180 to 180.
          </p>
          {locationError && <Alert>{locationError}</Alert>}
        </div>
        {assessQuery.isPending && assessParams && (
          <p className="mt-3 text-sm text-slate-500">Assessing…</p>
        )}
        {assessQuery.isError && <Alert>Could not assess this location.</Alert>}
        {assessQuery.data && (
          <div className="mt-3">
            <ScoreCard assessment={assessQuery.data} />
            {assessQuery.data.factors.length > 0 && (
              <div className="mt-3">
                <h3 className="text-xs font-semibold text-slate-700">
                  Factor breakdown
                </h3>
                <ul className="mt-1 space-y-1 text-xs text-slate-600">
                  {assessQuery.data.factors.map((factor) => (
                    <li key={factor.key} className="flex justify-between gap-2">
                      <span>{factor.label}</span>
                      <span className="font-mono">
                        {factor.impact > 0 ? '+' : ''}
                        {factor.impact}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
      </section>
    </div>
  );
}
