import { useState, type FormEvent } from 'react';
import { Alert } from '../../components/Alert';
import { getApiErrorMessage } from '../auth/api';
import { searchLocations } from './api';
import type { GeocodeResult } from './types';

type SearchStatus = 'idle' | 'searching' | 'success' | 'error';

type SearchBarProps = {
  onSelectResult: (result: GeocodeResult) => void;
};

export function SearchBar({ onSelectResult }: SearchBarProps) {
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<GeocodeResult[] | null>(null);
  const [status, setStatus] = useState<SearchStatus>('idle');
  const [error, setError] = useState<string | null>(null);

  const [latText, setLatText] = useState('');
  const [lonText, setLonText] = useState('');
  const [coordError, setCoordError] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const cleaned = query.trim();
    if (cleaned.length < 2) {
      setStatus('error');
      setError('Enter at least 2 characters to search.');
      setResults(null);
      return;
    }
    setStatus('searching');
    setError(null);
    setResults(null);
    try {
      const response = await searchLocations(cleaned);
      setResults(response.results);
      setStatus('success');
    } catch (searchError) {
      setStatus('error');
      setError(
        getApiErrorMessage(
          searchError,
          'Could not search for places. Try again.',
        ),
      );
    }
  }

  function handleCoordinates(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setCoordError(null);
    const lat = Number(latText);
    const lon = Number(lonText);
    if (latText.trim() === '' || lonText.trim() === '' || !Number.isFinite(lat) || !Number.isFinite(lon)) {
      setCoordError('Enter valid latitude and longitude values.');
      return;
    }
    if (lat < -90 || lat > 90) {
      setCoordError('Latitude must be between -90 and 90.');
      return;
    }
    if (lon < -180 || lon > 180) {
      setCoordError('Longitude must be between -180 and 180.');
      return;
    }
    onSelectResult({
      place_id: null,
      display_name: `${lat.toFixed(5)}, ${lon.toFixed(5)}`,
      latitude: lat,
      longitude: lon,
      result_type: null,
      importance: null,
      bounding_box: null,
    });
  }

  return (
    <section
      aria-label="Location search"
      className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm"
    >
      <form role="search" onSubmit={(event) => void handleSubmit(event)}>
        <label
          htmlFor="map-search"
          className="block text-sm font-medium text-slate-700"
        >
          Search a place in India
        </label>
        <div className="mt-1.5 flex gap-2">
          <input
            id="map-search"
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="City, locality or address"
            autoComplete="off"
            className="min-w-0 flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm placeholder:text-slate-400 focus:border-sky-500 focus:outline-none focus:ring-2 focus:ring-sky-200"
          />
          <button
            type="submit"
            disabled={status === 'searching'}
            className="shrink-0 rounded-lg bg-slate-900 px-3 py-2 text-sm font-semibold text-white transition-colors hover:bg-slate-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {status === 'searching' ? 'Searching…' : 'Search'}
          </button>
        </div>
      </form>

      {error && (
        <div className="mt-2">
          <Alert>{error}</Alert>
        </div>
      )}

      {status === 'success' && results && results.length === 0 && (
        <p role="status" className="mt-2 text-xs text-slate-600">
          No places found. Try a city or locality name.
        </p>
      )}

      {results && results.length > 0 && (
        <ul
          aria-label="Location suggestions"
          className="mt-2 max-h-56 space-y-1 overflow-y-auto"
        >
          {results.map((result, index) => (
            <li key={result.place_id ?? `${result.display_name}-${index}`}>
              <button
                type="button"
                onClick={() => {
                  onSelectResult(result);
                  setQuery(result.display_name);
                  setResults(null);
                  setStatus('idle');
                }}
                className="w-full rounded-lg px-2 py-1.5 text-left text-xs text-slate-700 transition-colors hover:bg-sky-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500"
              >
                {result.display_name}
              </button>
            </li>
          ))}
        </ul>
      )}

      <form onSubmit={handleCoordinates} className="mt-3 border-t border-slate-200 pt-3">
        <p className="text-xs font-medium text-slate-600">
          Or enter coordinates directly
        </p>
        <div className="mt-1.5 flex gap-2">
          <input
            type="text"
            inputMode="decimal"
            value={latText}
            onChange={(event) => setLatText(event.target.value)}
            placeholder="Latitude"
            aria-label="Manual latitude"
            className="min-w-0 flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm placeholder:text-slate-400 focus:border-sky-500 focus:outline-none focus:ring-2 focus:ring-sky-200"
          />
          <input
            type="text"
            inputMode="decimal"
            value={lonText}
            onChange={(event) => setLonText(event.target.value)}
            placeholder="Longitude"
            aria-label="Manual longitude"
            className="min-w-0 flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm placeholder:text-slate-400 focus:border-sky-500 focus:outline-none focus:ring-2 focus:ring-sky-200"
          />
          <button
            type="submit"
            className="shrink-0 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700 transition-colors hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500"
          >
            Go
          </button>
        </div>
        {coordError && (
          <div className="mt-2">
            <Alert>{coordError}</Alert>
          </div>
        )}
      </form>
    </section>
  );
}
