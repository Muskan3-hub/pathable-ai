import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { useCallback, useEffect, useState } from 'react';
import { useNavigate, useOutletContext } from 'react-router-dom';
import { Alert } from '../../components/Alert';
import { getApiErrorMessage } from '../auth/api';
import { fetchCategories } from '../reports/api';
import type {
  ReportCategory,
  Severity,
  VerificationStatus,
} from '../reports/types';
import { useGeolocation } from '../reports/useGeolocation';
import { fetchMapObstructions, fetchNearbyObstructions } from './api';
import { fetchAccessibilityArea, fetchAccessibilityAssess } from '../accessibility/api';
import {
  INDIA_BOUNDS,
  MAP_PAGE_SIZE,
  NEARBY_PAGE_SIZE,
  RADIUS_OPTIONS,
} from './config';
import { FiltersPanel } from './FiltersPanel';
import { formatDistance, SEVERITY_COLORS, INACTIVE_COLOR } from './markers';
import { MapView, type GeoPosition, type MapCommand } from './MapView';
import { NearbyPanel } from './NearbyPanel';
import { SearchBar } from './SearchBar';
import type {
  GeocodeResult,
  MapBounds,
  NearbyObstruction,
} from './types';

const MAP_GEO_MESSAGES = {
  denied:
    'Location permission was denied. Allow location access in your browser to find nearby reports.',
  unavailable:
    'Your location is not available now. Check that location services are on and try again.',
  timeout: 'The location request timed out. Try again.',
  unsupported: 'Location is not available in this browser.',
  generic: 'Could not get your location. Try again.',
};

function roundCoordinate(value: number): number {
  return Number(value.toFixed(6));
}

function sameBounds(first: MapBounds, second: MapBounds): boolean {
  return (
    first.min_lon === second.min_lon &&
    first.min_lat === second.min_lat &&
    first.max_lon === second.max_lon &&
    first.max_lat === second.max_lat
  );
}

function LegendDot({
  color,
  label,
  mark,
  variant,
}: {
  color: string;
  label: string;
  mark?: string;
  variant?: 'pending' | 'verified' | 'inactive';
}) {
  return (
    <span className="inline-flex items-center gap-1.5 text-[11px] text-slate-700">
      <span
        className={`inline-flex h-3.5 w-3.5 items-center justify-center rounded-full border text-[8px] font-bold text-white ${
          variant === 'verified'
            ? 'border-slate-900'
            : variant === 'inactive'
              ? 'border-dashed border-slate-600'
              : 'border-white'
        }`}
        style={{ backgroundColor: color }}
      >
        {mark ?? ''}
      </span>
      {label}
    </span>
  );
}

export function MapPage() {
  const navigate = useNavigate();
  const { navOpen } = useOutletContext<{ navOpen: boolean }>();

  const categoriesQuery = useQuery({
    queryKey: ['categories'],
    queryFn: fetchCategories,
    staleTime: 5 * 60_000,
  });

  const [bounds, setBounds] = useState<MapBounds>(INDIA_BOUNDS);
  const [categoryId, setCategoryId] = useState('');
  const [severity, setSeverity] = useState<'' | Severity>('');
  const [status, setStatus] = useState<'' | VerificationStatus>('');
  const [activeOnly, setActiveOnly] = useState(true);

  const [nearbyMode, setNearbyMode] = useState(false);
  const [radiusM, setRadiusM] = useState(1000);
  const [nearbyPage, setNearbyPage] = useState(1);

  const [userLocation, setUserLocation] = useState<GeoPosition | null>(null);
  const [mapCommand, setMapCommand] = useState<MapCommand | null>(null);
  const [activeReportId, setActiveReportId] = useState<string | null>(null);

  const [selectedPoint, setSelectedPoint] = useState<{
    latitude: number;
    longitude: number;
  } | null>(null);
  const [selectedLatText, setSelectedLatText] = useState('');
  const [selectedLonText, setSelectedLonText] = useState('');
  const [selectedError, setSelectedError] = useState<string | null>(null);

  const effectiveActiveOnly =
    status === 'rejected' || status === 'expired' ? false : activeOnly;

  const mapQuery = useQuery({
    queryKey: [
      'map',
      'obstructions',
      bounds,
      categoryId,
      severity,
      status,
      effectiveActiveOnly,
    ],
    queryFn: () =>
      fetchMapObstructions({
        ...bounds,
        category_id: categoryId || undefined,
        severity: severity || undefined,
        status: status || undefined,
        active_only: effectiveActiveOnly,
        page: 1,
        page_size: MAP_PAGE_SIZE,
      }),
    enabled: !nearbyMode,
    placeholderData: keepPreviousData,
  });

  const nearbyQuery = useQuery({
    queryKey: [
      'map',
      'nearby',
      userLocation?.latitude,
      userLocation?.longitude,
      radiusM,
      categoryId,
      severity,
      status,
      effectiveActiveOnly,
      nearbyPage,
    ],
    queryFn: () =>
      fetchNearbyObstructions({
        latitude: userLocation?.latitude ?? 0,
        longitude: userLocation?.longitude ?? 0,
        radius_m: radiusM,
        category_id: categoryId || undefined,
        severity: severity || undefined,
        status: status || undefined,
        active_only: effectiveActiveOnly,
        page: nearbyPage,
        page_size: NEARBY_PAGE_SIZE,
      }),
    enabled: nearbyMode && userLocation !== null,
    placeholderData: keepPreviousData,
  });

  const areaAccessibilityQuery = useQuery({
    queryKey: ['accessibility', 'area', bounds],
    queryFn: () =>
      fetchAccessibilityArea({
        min_lon: bounds.min_lon,
        min_lat: bounds.min_lat,
        max_lon: bounds.max_lon,
        max_lat: bounds.max_lat,
      }),
    enabled: !nearbyMode,
    staleTime: 60_000,
  });

  const activeQuery = nearbyMode ? nearbyQuery : mapQuery;
  const activeData = activeQuery.data;
  const reports = activeData?.items ?? [];
  const total = activeData?.total ?? 0;

  useEffect(() => {
    if (
      activeReportId &&
      !activeQuery.isFetching &&
      !reports.some((report) => report.id === activeReportId)
    ) {
      setActiveReportId(null);
    }
  }, [activeQuery.isFetching, activeReportId, reports]);

  const geolocation = useGeolocation(
    (latitude, longitude, accuracy) => {
      setUserLocation({ latitude, longitude, accuracy });
      setMapCommand({
        type: 'setView',
        center: [latitude, longitude],
        zoom: 14,
        nonce: Date.now(),
      });
    },
    MAP_GEO_MESSAGES,
  );

  const accessibilityQuery = useQuery({
    queryKey: [
      'accessibility',
      'assess',
      selectedPoint?.latitude,
      selectedPoint?.longitude,
    ],
    queryFn: () =>
      fetchAccessibilityAssess({
        latitude: selectedPoint!.latitude,
        longitude: selectedPoint!.longitude,
        radius_m: 200,
      }),
    enabled: selectedPoint !== null,
    staleTime: 30_000,
  });

  const handleBoundsChange = useCallback((next: MapBounds) => {
    setBounds((current) => (sameBounds(current, next) ? current : next));
  }, []);

  const handleMapClick = useCallback((latitude: number, longitude: number) => {
    const lat = roundCoordinate(latitude);
    const lng = roundCoordinate(longitude);
    setSelectedPoint({ latitude: lat, longitude: lng });
    setSelectedLatText(lat.toFixed(6));
    setSelectedLonText(lng.toFixed(6));
    setSelectedError(null);
  }, []);

  function updateSelectedPoint(latText: string, lonText: string) {
    const lat = Number(latText);
    const lon = Number(lonText);
    if (
      latText.trim() !== '' &&
      lonText.trim() !== '' &&
      Number.isFinite(lat) &&
      Number.isFinite(lon) &&
      lat >= -90 &&
      lat <= 90 &&
      lon >= -180 &&
      lon <= 180
    ) {
      setSelectedPoint({
        latitude: roundCoordinate(lat),
        longitude: roundCoordinate(lon),
      });
    }
  }

  function handleSelectedLatChange(value: string) {
    setSelectedLatText(value);
    updateSelectedPoint(value, selectedLonText);
  }

  function handleSelectedLonChange(value: string) {
    setSelectedLonText(value);
    updateSelectedPoint(selectedLatText, value);
  }

  function goToNewReport(latitude: number, longitude: number) {
    navigate(
      `/reports/new?lat=${latitude.toFixed(6)}&lon=${longitude.toFixed(6)}`,
    );
  }

  function handleReportSelected() {
    const lat = Number(selectedLatText);
    const lon = Number(selectedLonText);
    if (
      selectedLatText.trim() === '' ||
      selectedLonText.trim() === '' ||
      !Number.isFinite(lat) ||
      !Number.isFinite(lon)
    ) {
      setSelectedError('Enter valid latitude and longitude values.');
      return;
    }
    if (lat < -90 || lat > 90) {
      setSelectedError('Latitude must be between -90 and 90.');
      return;
    }
    if (lon < -180 || lon > 180) {
      setSelectedError('Longitude must be between -180 and 180.');
      return;
    }
    goToNewReport(lat, lon);
  }

  function handleReportFromToolbar() {
    if (selectedPoint) {
      goToNewReport(selectedPoint.latitude, selectedPoint.longitude);
      return;
    }
    const centerLat = (bounds.min_lat + bounds.max_lat) / 2;
    const centerLon = (bounds.min_lon + bounds.max_lon) / 2;
    goToNewReport(centerLat, centerLon);
  }

  function handleCategoryChange(value: string) {
    setCategoryId(value);
    setNearbyPage(1);
  }

  function handleSeverityChange(value: '' | Severity) {
    setSeverity(value);
    setNearbyPage(1);
  }

  function handleStatusChange(value: '' | VerificationStatus) {
    const wasInactive = status === 'rejected' || status === 'expired';
    setStatus(value);
    setNearbyPage(1);
    if (value === 'rejected' || value === 'expired') {
      setActiveOnly(false);
    } else if (wasInactive) {
      setActiveOnly(true);
    }
  }

  function clearFilters() {
    setCategoryId('');
    setSeverity('');
    setStatus('');
    setActiveOnly(true);
    setRadiusM(1000);
    setNearbyPage(1);
  }

  const hasActiveFilters =
    categoryId !== '' ||
    severity !== '' ||
    status !== '' ||
    !activeOnly ||
    radiusM !== 1000;

  function startNearby() {
    if (!userLocation) {
      return;
    }
    setNearbyPage(1);
    setNearbyMode(true);
    setMapCommand({
      type: 'setView',
      center: [userLocation.latitude, userLocation.longitude],
      zoom: 14,
      nonce: Date.now(),
    });
  }

  function locateUser() {
    geolocation.locate();
  }

  function recenterOnUser() {
    if (!userLocation) {
      return;
    }
    setMapCommand({
      type: 'setView',
      center: [userLocation.latitude, userLocation.longitude],
      zoom: 15,
      nonce: Date.now(),
    });
  }

  function resetMap() {
    setSelectedPoint(null);
    setSelectedLatText('');
    setSelectedLonText('');
    setSelectedError(null);
    setMapCommand({ type: 'reset', nonce: Date.now() });
  }

  function handleSelectSearchResult(result: GeocodeResult) {
    if (result.bounding_box) {
      setMapCommand({
        type: 'fitBounds',
        bounds: [
          [result.bounding_box.south, result.bounding_box.west],
          [result.bounding_box.north, result.bounding_box.east],
        ],
        nonce: Date.now(),
      });
    } else {
      setMapCommand({
        type: 'setView',
        center: [result.latitude, result.longitude],
        zoom: 14,
        nonce: Date.now(),
      });
    }
  }

  function handleShowNearbyReport(report: NearbyObstruction) {
    setMapCommand({
      type: 'setView',
      center: [report.latitude, report.longitude],
      zoom: 16,
      nonce: Date.now(),
    });
    setActiveReportId(report.id);
  }

  function handleRadiusChange(radius: number) {
    setRadiusM(radius);
    setNearbyPage(1);
  }

  const countLabel = nearbyMode
    ? `${total} ${total === 1 ? 'report' : 'reports'} within ${
        RADIUS_OPTIONS.find((option) => option.value === radiusM)?.label ??
        formatDistance(radiusM)
      }${total > reports.length ? ` · showing ${reports.length}` : ''}`
    : `${total} ${total === 1 ? 'obstruction' : 'obstructions'} in view${
        total > reports.length ? ` · showing ${reports.length}` : ''
      }`;

  const selectedRadiusLabel =
    RADIUS_OPTIONS.find((option) => option.value === radiusM)?.label ??
    formatDistance(radiusM);

  const categories: ReportCategory[] = categoriesQuery.data ?? [];

  return (
    <div className="mx-auto max-w-[1400px] space-y-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
          Accessibility map
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Explore reported obstructions across India. Click the map to choose
          a location for a new report.
        </p>
      </div>

      <div className="grid gap-4 lg:grid-cols-[360px_minmax(0,1fr)]">
        <aside className="order-2 space-y-4 lg:order-1">
          <SearchBar onSelectResult={handleSelectSearchResult} />

          {geolocation.status === 'error' && geolocation.error && (
            <Alert>{geolocation.error}</Alert>
          )}

          {userLocation && (
            <section
              aria-label="Your location"
              className="rounded-xl border border-sky-200 bg-sky-50 p-4 text-xs text-sky-900 shadow-sm"
            >
              <h2 className="text-sm font-semibold text-sky-950">
                Your location
              </h2>
              <p className="mt-1 font-mono">
                {userLocation.latitude.toFixed(5)},{' '}
                {userLocation.longitude.toFixed(5)}
              </p>
              {userLocation.accuracy !== null && (
                <p className="mt-0.5 text-sky-800">
                  Accurate to about {Math.round(userLocation.accuracy)} m.
                </p>
              )}
            </section>
          )}

          <FiltersPanel
            categories={categories}
            categoriesLoading={categoriesQuery.isPending}
            categoriesError={categoriesQuery.isError}
            categoryId={categoryId}
            onCategoryChange={handleCategoryChange}
            severity={severity}
            onSeverityChange={handleSeverityChange}
            status={status}
            onStatusChange={handleStatusChange}
            activeOnly={activeOnly}
            onActiveOnlyChange={setActiveOnly}
            onClear={clearFilters}
            hasActiveFilters={hasActiveFilters}
          />

          {selectedPoint && (
            <section
              aria-label="Selected location"
              className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h2 className="text-sm font-semibold text-slate-900">
                    Selected location
                  </h2>
                  <p className="mt-0.5 text-xs text-slate-500">
                    Click the map again, drag the pin, or edit the coordinates
                    to adjust the point.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setSelectedPoint(null);
                    setSelectedLatText('');
                    setSelectedLonText('');
                    setSelectedError(null);
                  }}
                  className="shrink-0 rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500"
                >
                  Clear
                </button>
              </div>

              <div className="mt-3 grid grid-cols-2 gap-3">
                <div>
                  <label
                    htmlFor="map-selected-lat"
                    className="block text-xs font-medium text-slate-600"
                  >
                    Latitude
                  </label>
                  <input
                    id="map-selected-lat"
                    type="text"
                    inputMode="decimal"
                    value={selectedLatText}
                    onChange={(event) =>
                      handleSelectedLatChange(event.target.value)
                    }
                    className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono text-xs text-slate-900 shadow-sm focus:border-sky-500 focus:outline-none focus:ring-2 focus:ring-sky-200"
                  />
                </div>
                <div>
                  <label
                    htmlFor="map-selected-lon"
                    className="block text-xs font-medium text-slate-600"
                  >
                    Longitude
                  </label>
                  <input
                    id="map-selected-lon"
                    type="text"
                    inputMode="decimal"
                    value={selectedLonText}
                    onChange={(event) =>
                      handleSelectedLonChange(event.target.value)
                    }
                    className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono text-xs text-slate-900 shadow-sm focus:border-sky-500 focus:outline-none focus:ring-2 focus:ring-sky-200"
                  />
                </div>
              </div>

              {selectedError && (
                <div className="mt-2">
                  <Alert>{selectedError}</Alert>
                </div>
              )}

              {accessibilityQuery.data && (
                <div className="mt-3 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700">
                  <p className="font-semibold text-slate-900">
                    Accessibility:{' '}
                    {accessibilityQuery.data.accessibility_score === null
                      ? 'Unknown'
                      : `${accessibilityQuery.data.accessibility_score}/100`}
                  </p>
                  <p className="mt-0.5">
                    {accessibilityQuery.data.classification} · Confidence{' '}
                    {accessibilityQuery.data.confidence_score}/100
                  </p>
                  {accessibilityQuery.data.unknown_factors.length > 0 && (
                    <p className="mt-1 text-amber-700">
                      {accessibilityQuery.data.unknown_factors.length} unknown factor(s)
                    </p>
                  )}
                </div>
              )}

              <button
                type="button"
                onClick={handleReportSelected}
                className="mt-3 w-full rounded-lg bg-sky-600 px-3 py-2 text-sm font-semibold text-white transition-colors hover:bg-sky-500 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-600"
              >
                Report obstruction here
              </button>
            </section>
          )}

          <NearbyPanel
            hasLocation={userLocation !== null}
            radiusM={radiusM}
            onRadiusChange={handleRadiusChange}
            active={nearbyMode}
            onStart={startNearby}
            onStop={() => setNearbyMode(false)}
            data={nearbyQuery.data}
            isPending={nearbyQuery.isPending}
            isFetching={nearbyQuery.isFetching}
            isError={nearbyQuery.isError}
            errorMessage={
              nearbyQuery.isError
                ? getApiErrorMessage(
                    nearbyQuery.error,
                    'Could not load nearby reports.',
                  )
                : null
            }
            onRetry={() => void nearbyQuery.refetch()}
            onPageChange={setNearbyPage}
            onShowReport={handleShowNearbyReport}
          />
        </aside>

        <section className="order-1 flex min-h-[480px] flex-col overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm lg:order-2">
          <div className="flex flex-wrap items-center gap-2 border-b border-slate-200 p-3">
            <button
              type="button"
              onClick={locateUser}
              disabled={geolocation.status === 'locating'}
              className="rounded-lg border border-sky-600 bg-white px-3 py-1.5 text-sm font-semibold text-sky-700 transition-colors hover:bg-sky-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {geolocation.status === 'locating' ? 'Locating…' : 'Locate me'}
            </button>
            {userLocation && (
              <button
                type="button"
                onClick={recenterOnUser}
                className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500"
              >
                Recenter
              </button>
            )}
            <button
              type="button"
              onClick={resetMap}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500"
            >
              Reset map
            </button>
            <button
              type="button"
              onClick={handleReportFromToolbar}
              className="rounded-lg bg-sky-600 px-3 py-1.5 text-sm font-semibold text-white transition-colors hover:bg-sky-500 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-600"
            >
              Report obstruction
            </button>
            <span
              role="status"
              aria-live="polite"
              className="ml-auto rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-700"
            >
              {activeData
                ? countLabel
                : activeQuery.isError
                  ? 'Obstructions unavailable'
                  : 'Loading obstructions…'}
            </span>
          </div>

          <div
            className={`relative h-[55vh] min-h-[380px] w-full lg:h-[70vh] ${
              navOpen ? 'pointer-events-none' : ''
            }`}
          >
            <MapView
              reports={reports}
              selectedPoint={selectedPoint}
              userLocation={userLocation}
              activeReportId={activeReportId}
              command={mapCommand}
              onMapClick={handleMapClick}
              onBoundsChange={handleBoundsChange}
              onSelectReport={setActiveReportId}
              onCloseReport={(reportId) =>
                setActiveReportId((current) =>
                  current === reportId ? null : current,
                )
              }
            />

            <div className="pointer-events-none absolute right-3 top-3 z-[450] flex flex-col items-end gap-2">
              {activeQuery.isFetching && activeData && (
                <span className="rounded-full bg-slate-900/80 px-2.5 py-1 text-[11px] font-medium text-white">
                  Updating…
                </span>
              )}
              {activeQuery.isPending && !activeData && (
                <span className="rounded-full bg-slate-900/80 px-2.5 py-1 text-[11px] font-medium text-white">
                  Loading obstructions…
                </span>
              )}
            </div>

            {activeQuery.isError && !activeData && (
              <div className="absolute left-1/2 top-4 z-[460] w-[min(90%,380px)] -translate-x-1/2">
                <div className="rounded-lg border border-red-200 bg-white p-3 shadow-lg">
                  <Alert>
                    {getApiErrorMessage(
                      activeQuery.error,
                      'Could not load obstructions for this area.',
                    )}
                  </Alert>
                  <button
                    type="button"
                    onClick={() => void activeQuery.refetch()}
                    className="mt-2 rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500"
                  >
                    Retry
                  </button>
                </div>
              </div>
            )}

            {areaAccessibilityQuery.data && (
              <div className="pointer-events-none absolute left-3 top-3 z-[450] rounded-lg border border-slate-200 bg-white/95 px-3 py-2 text-xs shadow-md">
                <p className="font-semibold text-slate-700">
                  Area accessibility:{' '}
                  {areaAccessibilityQuery.data.accessibility_score === null
                    ? 'Unknown'
                    : `${areaAccessibilityQuery.data.accessibility_score}/100`}
                </p>
                <p className="text-slate-500">
                  {areaAccessibilityQuery.data.classification}
                </p>
              </div>
            )}

            {activeData && reports.length === 0 && !activeQuery.isFetching && (
              <div className="pointer-events-none absolute left-1/2 top-4 z-[450] w-[min(90%,360px)] -translate-x-1/2 rounded-lg border border-slate-200 bg-white/95 px-4 py-3 text-center text-xs text-slate-600 shadow-md">
                {nearbyMode
                  ? `No obstructions found within ${selectedRadiusLabel} of your location.`
                  : 'No obstructions match these filters in this area. Move the map or change the filters.'}
              </div>
            )}

            <div className="pointer-events-none absolute bottom-3 left-3 z-[450] max-w-[260px] rounded-lg border border-slate-200 bg-white/95 p-2.5 shadow-md">
              <p className="text-[11px] font-semibold text-slate-700">
                Marker colour: severity
              </p>
              <div className="mt-1 grid grid-cols-2 gap-x-3 gap-y-1">
                <LegendDot color={SEVERITY_COLORS.low} label="Low" variant="pending" />
                <LegendDot color={SEVERITY_COLORS.medium} label="Medium" variant="pending" />
                <LegendDot color={SEVERITY_COLORS.high} label="High" variant="pending" />
                <LegendDot color={SEVERITY_COLORS.critical} label="Critical" variant="pending" />
              </div>
              <p className="mt-2 text-[11px] font-semibold text-slate-700">
                Marker mark: status
              </p>
              <div className="mt-1 grid grid-cols-2 gap-x-3 gap-y-1">
                <LegendDot color="#0284c7" label="Pending" variant="pending" />
                <LegendDot color="#0f172a" label="Verified" mark="✓" variant="verified" />
                <LegendDot color={INACTIVE_COLOR} label="Rejected" mark="×" variant="inactive" />
                <LegendDot color={INACTIVE_COLOR} label="Expired" mark="–" variant="inactive" />
              </div>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}
