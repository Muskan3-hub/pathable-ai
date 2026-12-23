import 'leaflet/dist/leaflet.css';
import { useEffect, useState } from 'react';
import { MapContainer, Marker, Polyline, TileLayer, useMapEvents } from 'react-leaflet';
import L from 'leaflet';
import { Alert } from '../../components/Alert';
import { getApiErrorMessage } from '../auth/api';
import {
  MAP_DEFAULT_CENTER,
  MAP_DEFAULT_ZOOM,
  MAP_MAX_ZOOM,
  MAP_MIN_ZOOM,
  MAP_TILE_ATTRIBUTION,
  MAP_TILE_MAX_ZOOM,
  MAP_TILE_URL,
} from '../map/config';
import { searchLocations } from '../map/api';
import type { GeocodeResult } from '../map/types';
import { planRoute, fetchNetworkStatus } from './api';
import type { MobilityProfile, OptimizationPreference, RouteAlternative, RoutePlanResponse } from './types';

function ClickHandler({ onClick }: { onClick: (lat: number, lon: number) => void }) {
  useMapEvents({
    click(e) {
      onClick(e.latlng.lat, e.latlng.lng);
    },
  });
  return null;
}

export function RoutePlanningPage() {
  const [origin, setOrigin] = useState<{ lat: number; lon: number } | null>(null);
  const [destination, setDestination] = useState<{ lat: number; lon: number } | null>(null);
  const [sourcePlace, setSourcePlace] = useState('');
  const [destinationPlace, setDestinationPlace] = useState('');
  const [resolvingSource, setResolvingSource] = useState(false);
  const [resolvingDestination, setResolvingDestination] = useState(false);
  const [locationError, setLocationError] = useState<string | null>(null);
  const [profile, setProfile] = useState<MobilityProfile>('general');
  const [optimization, setOptimization] = useState<OptimizationPreference>('balanced');
  const [avoidStairs, setAvoidStairs] = useState(true);
  const [preferRamps, setPreferRamps] = useState(true);
  const [avoidSteep, setAvoidSteep] = useState(true);
  const [preferSmooth, setPreferSmooth] = useState(true);
  const [avoidObs, setAvoidObs] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<RoutePlanResponse | null>(null);
  const [selectedAlt, setSelectedAlt] = useState<number>(0);
  const [network, setNetwork] = useState<{ available: boolean; node_count: number; edge_count: number } | null>(null);

  useEffect(() => {
    fetchNetworkStatus()
      .then((n) => setNetwork({ available: n.available, node_count: n.node_count, edge_count: n.edge_count }))
      .catch(() => setNetwork(null));
  }, []);

  function handleMapClick(lat: number, lon: number) {
    if (!origin) setOrigin({ lat, lon });
    else if (!destination) setDestination({ lat, lon });
    else {
      setOrigin({ lat, lon });
      setDestination(null);
      setResult(null);
    }
  }

  async function resolveSource(): Promise<{ lat: number; lon: number } | null> {
    const cleaned = sourcePlace.trim();
    if (cleaned.length === 0) {
      setLocationError('Enter a source place name or address.');
      return null;
    }
    setResolvingSource(true);
    setLocationError(null);
    try {
      const response = await searchLocations(cleaned, 1);
      if (response.results.length === 0) {
        setLocationError('Source location not found. Try a different place name.');
        return null;
      }
      const result: GeocodeResult = response.results[0];
      setOrigin({ lat: result.latitude, lon: result.longitude });
      return { lat: result.latitude, lon: result.longitude };
    } catch (resolveError) {
      setLocationError(getApiErrorMessage(resolveError, 'Could not resolve the source location. Try again.'));
      return null;
    } finally {
      setResolvingSource(false);
    }
  }

  async function resolveDestination(): Promise<{ lat: number; lon: number } | null> {
    const cleaned = destinationPlace.trim();
    if (cleaned.length === 0) {
      setLocationError('Enter a destination place name or address.');
      return null;
    }
    setResolvingDestination(true);
    setLocationError(null);
    try {
      const response = await searchLocations(cleaned, 1);
      if (response.results.length === 0) {
        setLocationError('Destination location not found. Try a different place name.');
        return null;
      }
      const result: GeocodeResult = response.results[0];
      setDestination({ lat: result.latitude, lon: result.longitude });
      return { lat: result.latitude, lon: result.longitude };
    } catch (resolveError) {
      setLocationError(getApiErrorMessage(resolveError, 'Could not resolve the destination location. Try again.'));
      return null;
    } finally {
      setResolvingDestination(false);
    }
  }

  async function handlePlan() {
    setError(null);
    let finalOrigin = origin;
    let finalDestination = destination;

    if (!finalOrigin && sourcePlace.trim() !== '') {
      finalOrigin = await resolveSource();
    }
    if (!finalDestination && destinationPlace.trim() !== '') {
      finalDestination = await resolveDestination();
    }

    if (!finalOrigin || !finalDestination) {
      setError('Enter and resolve both source and destination.');
      return;
    }
    if (
      !Number.isFinite(finalOrigin.lat) ||
      finalOrigin.lat < -90 ||
      finalOrigin.lat > 90 ||
      !Number.isFinite(finalOrigin.lon) ||
      finalOrigin.lon < -180 ||
      finalOrigin.lon > 180
    ) {
      setError('Source coordinates are invalid.');
      return;
    }
    if (
      !Number.isFinite(finalDestination.lat) ||
      finalDestination.lat < -90 ||
      finalDestination.lat > 90 ||
      !Number.isFinite(finalDestination.lon) ||
      finalDestination.lon < -180 ||
      finalDestination.lon > 180
    ) {
      setError('Destination coordinates are invalid.');
      return;
    }

    setLoading(true);
    try {
      const res = await planRoute({
        origin_latitude: finalOrigin.lat,
        origin_longitude: finalOrigin.lon,
        destination_latitude: finalDestination.lat,
        destination_longitude: finalDestination.lon,
        mobility_profile: profile,
        optimization,
        preferences: {
          avoid_stairs: avoidStairs,
          prefer_ramps: preferRamps,
          avoid_steep_inclines: avoidSteep,
          prefer_smooth_surfaces: preferSmooth,
          avoid_known_obstructions: avoidObs,
        },
      });
      setResult(res);
      setSelectedAlt(0);
    } catch (err: any) {
      setError(err?.response?.data?.detail ?? 'Could not plan route.');
      setResult(null);
    } finally {
      setLoading(false);
    }
  }

  function clearAll() {
    setOrigin(null);
    setDestination(null);
    setSourcePlace('');
    setDestinationPlace('');
    setLocationError(null);
    setResult(null);
    setError(null);
  }

  const originIcon = L.divIcon({ className: 'route-origin-marker', html: '<span style="background:#0284c7;color:#fff;border-radius:50%;padding:2px 6px;font-size:12px;">S</span>', iconSize: [24, 24] });
  const destIcon = L.divIcon({ className: 'route-dest-marker', html: '<span style="background:#dc2626;color:#fff;border-radius:50%;padding:2px 6px;font-size:12px;">D</span>', iconSize: [24, 24] });

  const selectedRoute: RouteAlternative | null =
    result && result.alternatives.length > 0
      ? result.alternatives[selectedAlt] ?? result.alternatives[0]
      : null;

  return (
    <div className="mx-auto max-w-6xl space-y-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Route planning</h1>
        <p className="mt-1 text-sm text-slate-600">
          Plan pedestrian routes using the OpenStreetMap pedestrian network and accessibility intelligence.
        </p>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm lg:col-span-1">
          <h2 className="text-sm font-semibold text-slate-900">Trip</h2>
          <div className="mt-3 space-y-3 text-sm">
            <div>
              <label className="block text-xs font-medium text-slate-600">Source</label>
              <div className="mt-1 flex gap-2">
                <input
                  value={sourcePlace}
                  onChange={(event) => setSourcePlace(event.target.value)}
                  placeholder="Place name or address"
                  className="min-w-0 flex-1 rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm"
                />
                <button
                  type="button"
                  onClick={() => void resolveSource()}
                  disabled={resolvingSource}
                  className="shrink-0 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-700 transition-colors hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {resolvingSource ? 'Resolving…' : 'Resolve'}
                </button>
              </div>
              <p className="mt-1 text-[11px] text-slate-500">
                {origin ? `${origin.lat.toFixed(5)}, ${origin.lon.toFixed(5)}` : 'No source selected'}
              </p>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600">Destination</label>
              <div className="mt-1 flex gap-2">
                <input
                  value={destinationPlace}
                  onChange={(event) => setDestinationPlace(event.target.value)}
                  placeholder="Place name or address"
                  className="min-w-0 flex-1 rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm"
                />
                <button
                  type="button"
                  onClick={() => void resolveDestination()}
                  disabled={resolvingDestination}
                  className="shrink-0 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-700 transition-colors hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {resolvingDestination ? 'Resolving…' : 'Resolve'}
                </button>
              </div>
              <p className="mt-1 text-[11px] text-slate-500">
                {destination ? `${destination.lat.toFixed(5)}, ${destination.lon.toFixed(5)}` : 'No destination selected'}
              </p>
            </div>
            {locationError && <Alert>{locationError}</Alert>}
            <div>
              <label className="block text-xs font-medium text-slate-600">Mobility profile</label>
              <select
                value={profile}
                onChange={(e) => setProfile(e.target.value as MobilityProfile)}
                className="mt-1 block w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm"
              >
                <option value="general">General pedestrian</option>
                <option value="wheelchair">Wheelchair user</option>
                <option value="elderly">Elderly pedestrian</option>
                <option value="mobility_difficulty">Mobility difficulty</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600">Optimization</label>
              <select
                value={optimization}
                onChange={(e) => setOptimization(e.target.value as OptimizationPreference)}
                className="mt-1 block w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm"
              >
                <option value="balanced">Balanced</option>
                <option value="fastest">Fastest</option>
                <option value="shortest">Shortest</option>
                <option value="accessible">Most accessible</option>
              </select>
            </div>
            <fieldset className="space-y-1">
              <legend className="text-xs font-medium text-slate-600">Preferences</legend>
              <label className="flex items-center gap-2 text-xs">
                <input type="checkbox" checked={avoidStairs} onChange={(e) => setAvoidStairs(e.target.checked)} /> Avoid stairs
              </label>
              <label className="flex items-center gap-2 text-xs">
                <input type="checkbox" checked={preferRamps} onChange={(e) => setPreferRamps(e.target.checked)} /> Prefer ramps
              </label>
              <label className="flex items-center gap-2 text-xs">
                <input type="checkbox" checked={avoidSteep} onChange={(e) => setAvoidSteep(e.target.checked)} /> Avoid steep inclines
              </label>
              <label className="flex items-center gap-2 text-xs">
                <input type="checkbox" checked={preferSmooth} onChange={(e) => setPreferSmooth(e.target.checked)} /> Prefer smooth surfaces
              </label>
              <label className="flex items-center gap-2 text-xs">
                <input type="checkbox" checked={avoidObs} onChange={(e) => setAvoidObs(e.target.checked)} /> Avoid known obstructions
              </label>
            </fieldset>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => void handlePlan()}
                disabled={loading}
                className="flex-1 rounded-lg bg-sky-600 px-3 py-2 text-sm font-semibold text-white hover:bg-sky-500 disabled:opacity-60"
              >
                {loading ? 'Planning…' : 'Find routes'}
              </button>
              <button
                type="button"
                onClick={clearAll}
                className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
              >
                Clear
              </button>
            </div>
            {network && (
              <p className="text-[11px] text-slate-500">
                Network: {network.available ? 'available' : 'unavailable'} ({network.node_count} nodes, {network.edge_count} edges)
              </p>
            )}
          </div>
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-2 shadow-sm lg:col-span-2">
          <div className="h-[420px] w-full overflow-hidden rounded-lg">
            <MapContainer
              center={MAP_DEFAULT_CENTER}
              zoom={MAP_DEFAULT_ZOOM}
              minZoom={MAP_MIN_ZOOM}
              maxZoom={MAP_MAX_ZOOM}
              scrollWheelZoom
              className="h-full w-full"
            >
              <TileLayer url={MAP_TILE_URL} attribution={MAP_TILE_ATTRIBUTION} maxZoom={MAP_TILE_MAX_ZOOM} />
              <ClickHandler onClick={handleMapClick} />
              {origin && <Marker position={[origin.lat, origin.lon]} icon={originIcon} />}
              {destination && <Marker position={[destination.lat, destination.lon]} icon={destIcon} />}
              {selectedRoute && (
                <Polyline
                  positions={selectedRoute.geometry.coordinates.map((c) => [c[1], c[0]])}
                  pathOptions={{ color: '#0284c7', weight: 4 }}
                />
              )}
            </MapContainer>
          </div>
          <p className="mt-2 text-xs text-slate-500">
            Optional: click the map to select source and destination. You can also enter place names above.
          </p>
        </section>
      </div>

      {error && <Alert>{error}</Alert>}

      {result && (
        <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-900">Routes</h2>
          <div className="mt-2 flex flex-wrap gap-2">
            {result.alternatives.map((alt, idx) => (
              <button
                key={idx}
                type="button"
                onClick={() => setSelectedAlt(idx)}
                className={`rounded-lg border px-3 py-1.5 text-xs font-medium ${
                  selectedAlt === idx
                    ? 'border-sky-600 bg-sky-50 text-sky-700'
                    : 'border-slate-300 text-slate-700 hover:bg-slate-50'
                }`}
              >
                {alt.label} — {(alt.distance_m / 1000).toFixed(2)} km
              </button>
            ))}
          </div>

          {selectedRoute && (
            <div className="mt-3 space-y-2 text-sm">
              <p>
                <span className="font-semibold">{selectedRoute.label}</span> ·{' '}
                {selectedRoute.distance_m} m · {Math.round(selectedRoute.duration_seconds)} s
              </p>
              <p className="text-xs text-slate-600">
                Accessibility:{' '}
                {selectedRoute.accessibility_score === null ? 'Unknown' : `${selectedRoute.accessibility_score}/100`} ·
                Confidence {selectedRoute.confidence_score ?? '—'}/100
              </p>
              {selectedRoute.classification && (
                <p className="text-xs text-slate-600">{selectedRoute.classification}</p>
              )}
              {selectedRoute.warnings.length > 0 && (
                <Alert>{selectedRoute.warnings.join(' ')}</Alert>
              )}
              {selectedRoute.unknown_factors.length > 0 && (
                <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
                  <p className="font-semibold">Unknown or missing data</p>
                  <ul className="mt-1 list-disc pl-4">
                    {selectedRoute.unknown_factors.map((f, i) => (
                      <li key={i}>{f}</li>
                    ))}
                  </ul>
                </div>
              )}
              {selectedRoute.known_obstacles.length > 0 && (
                <div className="text-xs text-slate-600">
                  <p className="font-semibold">Known obstacles</p>
                  <ul className="mt-1 list-disc pl-4">
                    {selectedRoute.known_obstacles.slice(0, 10).map((o) => (
                      <li key={o.id}>
                        {o.category} — {o.severity} ({o.status})
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              <p className="text-xs text-slate-500">{selectedRoute.explanation}</p>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
