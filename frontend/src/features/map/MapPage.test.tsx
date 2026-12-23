import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import {
  axiosError,
  mockAuthenticated,
  mockedClient,
  renderApp,
  resetMocks,
  testUser,
} from '../../test/utils';
import type { Report, ReportCategory } from '../reports/types';
import type {
  GeocodeResult,
  MapObstruction,
  NearbyObstruction,
} from './types';

const mapMock = vi.hoisted(() => ({
  on: vi.fn(),
  off: vi.fn(),
  getBounds: vi.fn(() => ({
    getWest: () => 68,
    getSouth: () => 8,
    getEast: () => 97,
    getNorth: () => 35,
  })),
  setView: vi.fn(),
  flyTo: vi.fn(),
  flyToBounds: vi.fn(),
}));

vi.mock('../../lib/api/client', () => ({
  apiClient: {
    get: vi.fn(),
    post: vi.fn(),
    patch: vi.fn(),
    delete: vi.fn(),
  },
}));

vi.mock('leaflet', () => ({
  divIcon: (options: unknown) => options,
}));

vi.mock('react-leaflet', async () => {
  const React = await import('react');
  return {
    MapContainer: ({
      children,
    }: {
      children?: import('react').ReactNode;
    }) =>
      React.createElement(
        'div',
        { 'data-testid': 'map-container' },
        children,
      ),
    TileLayer: ({ url }: { url: string }) =>
      React.createElement('div', {
        'data-testid': 'tile-layer',
        'data-url': url,
      }),
    Marker: ({
      position,
      title,
      children,
      eventHandlers,
    }: {
      position: [number, number];
      title?: string;
      children?: import('react').ReactNode;
      eventHandlers?: { click?: () => void };
    }) =>
      React.createElement(
        'div',
        {
          'data-testid': 'map-marker',
          'data-lat': String(position[0]),
          'data-lng': String(position[1]),
          'data-title': title ?? '',
        },
        title
          ? React.createElement(
              'button',
              {
                type: 'button',
                onClick: () => eventHandlers?.click?.(),
              },
              title,
            )
          : null,
        children,
      ),
    Popup: ({ children }: { children?: import('react').ReactNode }) =>
      React.createElement(
        'div',
        { 'data-testid': 'map-popup' },
        children,
      ),
    Circle: () => null,
    useMap: () => mapMock,
  };
});

const potholes: ReportCategory = {
  id: 'cat-1',
  name: 'Potholes',
  description: null,
};
const barriers: ReportCategory = {
  id: 'cat-2',
  name: 'Construction Barriers',
  description: null,
};
const categories: ReportCategory[] = [potholes, barriers];

const mapReport: MapObstruction = {
  id: 'rep-1',
  category: potholes,
  description: 'Deep pothole at the crossing.',
  latitude: 28.6139,
  longitude: 77.209,
  severity: 'high',
  verification_status: 'pending',
  is_active: true,
  has_image: true,
  created_at: '2026-12-01T10:00:00Z',
  expires_at: '2026-12-15T10:00:00Z',
};

const secondReport: MapObstruction = {
  id: 'rep-2',
  category: barriers,
  description: 'Scaffolding blocks the footpath.',
  latitude: 19.076,
  longitude: 72.8777,
  severity: 'low',
  verification_status: 'verified',
  is_active: true,
  has_image: false,
  created_at: '2026-12-02T10:00:00Z',
  expires_at: '2026-12-16T10:00:00Z',
};

const detailReport: Report = {
  id: 'rep-1',
  category: potholes,
  description: 'Full detail: a deep pothole at the crossing near the market.',
  latitude: 28.6139,
  longitude: 77.209,
  severity: 'high',
  verification_status: 'pending',
  is_active: true,
  reporter: { id: testUser.id, full_name: testUser.full_name },
  images: [
    {
      id: 'img-1',
      url: '/api/v1/reports/rep-1/images/img-1',
      uploaded_at: '2026-12-01T10:05:00Z',
      analysis: {
        id: 'ana-1',
        model_name: 'yolo11n',
        model_version: '8.4.251',
        model_license: 'AGPL-3.0',
        model_source: 'https://example.test/model',
        weights_sha256: null,
        confidence_threshold: 0.35,
        image_width: 640,
        image_height: 480,
        inference_ms: 90,
        detection_count: 1,
        detections: [
          {
            id: 'det-1',
            raw_label: 'car',
            obstruction_class: 'vehicles_blocking_footpaths',
            obstruction_class_label: 'Vehicles Blocking Footpaths',
            confidence: 0.94,
            bbox: { x: 0.1, y: 0.2, width: 0.3, height: 0.4 },
          },
        ],
        created_at: '2026-12-01T10:06:00Z',
        updated_at: '2026-12-01T10:06:00Z',
      },
    },
  ],
  created_at: '2026-12-01T10:00:00Z',
  updated_at: '2026-12-01T10:00:00Z',
  expires_at: '2026-12-15T10:00:00Z',
};

const searchResult: GeocodeResult = {
  place_id: 42,
  display_name: 'Connaught Place, New Delhi, Delhi, India',
  latitude: 28.6315,
  longitude: 77.2167,
  result_type: 'suburb',
  importance: 0.81,
  bounding_box: { south: 28.62, north: 28.64, west: 77.2, east: 77.23 },
};

let mapItems: MapObstruction[] = [];
let mapError: unknown = null;
let nearbyItems: NearbyObstruction[] = [];
let nearbyError: unknown = null;
let searchResults: GeocodeResult[] = [];
let searchError: unknown = null;

type GetConfig = { params?: Record<string, unknown> };

function setupGet() {
  mockAuthenticated();
  const client = mockedClient();
  const base = client.get.getMockImplementation() as
    | ((url: string, config?: GetConfig) => Promise<unknown>)
    | undefined;
  client.get.mockImplementation(async (url: string, config?: GetConfig) => {
    if (url === '/api/v1/categories') {
      return { data: categories };
    }
    if (url === '/api/v1/map/obstructions') {
      if (mapError) {
        throw mapError;
      }
      return {
        data: {
          items: mapItems,
          page: 1,
          page_size: 200,
          total: mapItems.length,
          pages: mapItems.length > 0 ? 1 : 0,
        },
      };
    }
    if (url === '/api/v1/map/nearby') {
      if (nearbyError) {
        throw nearbyError;
      }
      return {
        data: {
          items: nearbyItems,
          page: 1,
          page_size: 10,
          total: nearbyItems.length,
          pages: nearbyItems.length > 0 ? 1 : 0,
          radius_m: Number(config?.params?.radius_m ?? 1000),
          latitude: Number(config?.params?.lat ?? 0),
          longitude: Number(config?.params?.lon ?? 0),
        },
      };
    }
    if (url === '/api/v1/geocoding/search') {
      if (searchError) {
        throw searchError;
      }
      return {
        data: {
          query: String(config?.params?.q ?? ''),
          results: searchResults,
        },
      };
    }
    if (url === '/api/v1/reports/rep-1') {
      return { data: detailReport };
    }
    if (base) {
      return base(url, config);
    }
    throw new Error(`Unexpected GET ${url}`);
  });
}

function mapCalls(): (Record<string, unknown> | undefined)[] {
  return mockedClient()
    .get.mock.calls.filter(([url]) => url === '/api/v1/map/obstructions')
    .map(([, config]) => (config as GetConfig | undefined)?.params);
}

function nearbyCalls(): (Record<string, unknown> | undefined)[] {
  return mockedClient()
    .get.mock.calls.filter(([url]) => url === '/api/v1/map/nearby')
    .map(([, config]) => (config as GetConfig | undefined)?.params);
}

function setGeolocation(geolocation: unknown) {
  Object.defineProperty(navigator, 'geolocation', {
    value: geolocation,
    configurable: true,
  });
}

describe('MapPage', () => {
  beforeEach(() => {
    resetMocks();
    mapMock.on.mockClear();
    mapMock.off.mockClear();
    mapMock.setView.mockClear();
    mapMock.flyTo.mockClear();
    mapMock.flyToBounds.mockClear();
    setGeolocation(undefined);
    mapItems = [mapReport, secondReport];
    mapError = null;
    nearbyItems = [
      { ...mapReport, distance_m: 120.4 },
      { ...secondReport, distance_m: 850 },
    ];
    nearbyError = null;
    searchResults = [searchResult];
    searchError = null;
    setupGet();
  });

  it('renders the India map, tile layer, marker details and obstruction count', async () => {
    renderApp(['/map']);

    expect(
      await screen.findByRole('heading', { name: 'Accessibility map' }),
    ).toBeInTheDocument();
    expect(await screen.findByText('2 obstructions in view')).toBeInTheDocument();
    expect(screen.getByTestId('map-container')).toBeInTheDocument();
    expect(screen.getByTestId('tile-layer').getAttribute('data-url')).toContain(
      'tile.openstreetmap.org',
    );

    const markers = await screen.findAllByTestId('map-marker');
    expect(markers).toHaveLength(2);
    expect(
      screen.getByRole('button', {
        name: 'Potholes · High severity · Pending',
      }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole('button', {
        name: 'Construction Barriers · Low severity · Verified',
      }),
    ).toBeInTheDocument();
    expect(markers[0]).toHaveAttribute('data-lat', '28.6139');
    expect(markers[0]).toHaveAttribute('data-lng', '77.209');
    expect(markers[1]).toHaveAttribute('data-lat', '19.076');

    await waitFor(() => {
      const last = mapCalls().at(-1);
      expect(last).toMatchObject({
        max_lon: 97,
        min_lat: 8,
        active_only: true,
        page: 1,
        page_size: 200,
      });
      expect(last?.category_id).toBeUndefined();
      expect(last?.severity).toBeUndefined();
      expect(last?.status).toBeUndefined();
    });

    expect(
      screen.getByRole('combobox', { name: 'Category' }),
    ).toBeInTheDocument();
    const categoryOptions = screen
      .getByRole('combobox', { name: 'Category' })
      .querySelectorAll('option');
    expect(Array.from(categoryOptions).map((option) => option.textContent)).toEqual([
      'All categories',
      'Potholes',
      'Construction barriers',
    ]);
  });

  it('opens a marker popup with report details, image and AI summary', async () => {
    const user = userEvent.setup();
    renderApp(['/map']);
    await screen.findByText('2 obstructions in view');

    await user.click(
      screen.getByRole('button', {
        name: 'Potholes · High severity · Pending',
      }),
    );

    const popup = await screen.findByTestId('obstruction-popup');
    const inPopup = within(popup);
    expect(inPopup.getByText('Potholes')).toBeInTheDocument();
    expect(
      inPopup.getByRole('heading', { name: 'Community verification' }),
    ).toBeInTheDocument();
    expect(
      await inPopup.findByText('No verification activity yet.'),
    ).toBeInTheDocument();
    expect(inPopup.getByText('High severity')).toBeInTheDocument();
    expect(inPopup.getByText('Pending')).toBeInTheDocument();
    expect(
      await inPopup.findByText(
        'Full detail: a deep pothole at the crossing near the market.',
      ),
    ).toBeInTheDocument();
    expect(inPopup.getByText('Report date')).toBeInTheDocument();
    expect(inPopup.getByText('Location')).toBeInTheDocument();
    expect(
      await inPopup.findByAltText('Report image for Potholes'),
    ).toHaveAttribute(
      'src',
      'http://127.0.0.1:8000/api/v1/reports/rep-1/images/img-1',
    );
    expect(
      await inPopup.findByText('AI detection summary (1 target)'),
    ).toBeInTheDocument();
    expect(
      inPopup.getByText(/car · Vehicles Blocking Footpaths/),
    ).toBeInTheDocument();
    expect(
      inPopup.getByText(
        'AI results are hints, not proof. They do not confirm an obstruction.',
      ),
    ).toBeInTheDocument();
    expect(
      inPopup.getByRole('link', { name: 'View full report' }),
    ).toHaveAttribute('href', '/reports/rep-1');
    expect(mockedClient().get).toHaveBeenCalledWith('/api/v1/reports/rep-1');
  });

  it('filters by category, severity, status and clears the filters', async () => {
    const user = userEvent.setup();
    renderApp(['/map']);
    await screen.findByText('2 obstructions in view');

    await user.selectOptions(
      screen.getByRole('combobox', { name: 'Category' }),
      'cat-1',
    );
    await waitFor(() => {
      expect(mapCalls().at(-1)).toMatchObject({
        category_id: 'cat-1',
        active_only: true,
      });
    });

    await user.selectOptions(
      screen.getByRole('combobox', { name: 'Severity' }),
      'high',
    );
    await waitFor(() => {
      expect(mapCalls().at(-1)).toMatchObject({
        category_id: 'cat-1',
        severity: 'high',
        active_only: true,
      });
    });

    await user.selectOptions(
      screen.getByRole('combobox', { name: 'Verification status' }),
      'rejected',
    );
    await waitFor(() => {
      expect(mapCalls().at(-1)).toMatchObject({
        category_id: 'cat-1',
        severity: 'high',
        status: 'rejected',
        active_only: false,
      });
    });
    expect(
      screen.getByRole('checkbox', { name: /Active reports only/ }),
    ).toBeDisabled();

    await user.click(screen.getByRole('button', { name: 'Clear filters' }));
    await waitFor(() => {
      const last = mapCalls().at(-1);
      expect(last).toMatchObject({ active_only: true, page: 1 });
      expect(last?.category_id).toBeUndefined();
      expect(last?.severity).toBeUndefined();
      expect(last?.status).toBeUndefined();
    });
    const checkbox = screen.getByRole('checkbox', {
      name: /Active reports only/,
    });
    expect(checkbox).toBeChecked();
    expect(checkbox).toBeEnabled();

    await user.click(checkbox);
    await waitFor(() => {
      expect(mapCalls().at(-1)).toMatchObject({ active_only: false });
    });
  });

  it('shows empty and error states for map results', async () => {
    mapItems = [];
    const { unmount } = renderApp(['/map']);
    expect(
      await screen.findByText(
        'No obstructions match these filters in this area. Move the map or change the filters.',
      ),
    ).toBeInTheDocument();
    unmount();

    resetMocks();
    mapError = axiosError(500, 'Server error.');
    setupGet();
    renderApp(['/map']);
    expect(await screen.findByText('Server error.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Retry' })).toBeInTheDocument();
  });

  it('locates the user and lists nearby reports sorted by distance', async () => {
    const user = userEvent.setup();
    const getCurrentPosition = vi.fn((success: PositionCallback) => {
      success({
        coords: { latitude: 28.6139, longitude: 77.209, accuracy: 25 },
      } as GeolocationPosition);
    });
    setGeolocation({ getCurrentPosition });

    renderApp(['/map']);
    await screen.findByText('2 obstructions in view');

    await user.click(screen.getByRole('button', { name: 'Locate me' }));

    expect(await screen.findByText('Your location')).toBeInTheDocument();
    expect(screen.getByText('28.61390, 77.20900')).toBeInTheDocument();
    expect(screen.getByText('Accurate to about 25 m.')).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: 'Recenter' }),
    ).toBeInTheDocument();
    expect(mapMock.flyTo).toHaveBeenCalled();

    await user.click(
      screen.getByRole('button', { name: 'Find nearby reports' }),
    );

    await waitFor(() => {
      expect(nearbyCalls().at(-1)).toMatchObject({
        lat: 28.6139,
        lon: 77.209,
        radius_m: 1000,
        page: 1,
        page_size: 10,
        active_only: true,
      });
    });
    expect(
      await screen.findByText('2 reports within 1 km'),
    ).toBeInTheDocument();
    const nearbyList = within(
      screen.getByLabelText('Nearby report list'),
    );
    const nearbyButtons = nearbyList.getAllByRole('button');
    expect(nearbyButtons).toHaveLength(2);
    expect(nearbyButtons[0]).toHaveTextContent('Potholes');
    expect(nearbyButtons[0]).toHaveTextContent('120 m');
    expect(nearbyButtons[1]).toHaveTextContent('Construction Barriers');
    expect(nearbyButtons[1]).toHaveTextContent('850 m');

    await user.selectOptions(
      screen.getByRole('combobox', { name: 'Search radius' }),
      '2000',
    );
    await waitFor(() => {
      expect(nearbyCalls().at(-1)).toMatchObject({ radius_m: 2000 });
    });

    await user.click(screen.getByRole('button', { name: 'Back to map area' }));
    expect(screen.queryByLabelText('Nearby report list')).not.toBeInTheDocument();
  });

  it('shows a clear error when location permission is denied', async () => {
    const user = userEvent.setup();
    const getCurrentPosition = vi.fn(
      (_success: PositionCallback, error?: PositionErrorCallback) => {
        error?.({ code: 1 } as GeolocationPositionError);
      },
    );
    setGeolocation({ getCurrentPosition });

    renderApp(['/map']);
    await screen.findByText('2 obstructions in view');
    await user.click(screen.getByRole('button', { name: 'Locate me' }));

    expect(
      await screen.findByText(
        'Location permission was denied. Allow location access in your browser to find nearby reports.',
      ),
    ).toBeInTheDocument();
    expect(screen.queryByText('Your location')).not.toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: 'Find nearby reports' }),
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: 'Locate me' }),
    ).toBeEnabled();
  });

  it('searches for places, shows suggestions and handles empty and failed searches', async () => {
    const user = userEvent.setup();
    renderApp(['/map']);
    await screen.findByText('2 obstructions in view');

    const searchInput = screen.getByLabelText('Search a place in India');
    await user.type(searchInput, 'Connaught Place');
    await user.click(screen.getByRole('button', { name: 'Search' }));

    const suggestions = await screen.findByRole('list', {
      name: 'Location suggestions',
    });
    expect(mockedClient().get).toHaveBeenCalledWith(
      '/api/v1/geocoding/search',
      { params: { q: 'Connaught Place', limit: 5 } },
    );
    await user.click(
      within(suggestions).getByRole('button', {
        name: 'Connaught Place, New Delhi, Delhi, India',
      }),
    );
    await waitFor(() => {
      expect(mapMock.flyToBounds).toHaveBeenCalledWith(
        [
          [28.62, 77.2],
          [28.64, 77.23],
        ],
        { padding: [24, 24], maxZoom: 15 },
      );
    });
    expect(
      screen.queryByRole('list', { name: 'Location suggestions' }),
    ).not.toBeInTheDocument();

    searchResults = [];
    await user.clear(searchInput);
    await user.type(searchInput, 'Nowhere');
    await user.click(screen.getByRole('button', { name: 'Search' }));
    expect(
      await screen.findByText(
        'No places found. Try a city or locality name.',
      ),
    ).toBeInTheDocument();

    searchError = axiosError(
      502,
      'Location search is not available now. Try again later.',
    );
    await user.click(screen.getByRole('button', { name: 'Search' }));
    expect(
      await screen.findByText(
        'Location search is not available now. Try again later.',
      ),
    ).toBeInTheDocument();
  });

  it('selects a map location, adjusts it and opens the report form with those coordinates', async () => {
    const user = userEvent.setup();
    renderApp(['/map']);
    await screen.findByText('2 obstructions in view');

    const clickRegistration = mapMock.on.mock.calls.find(
      ([event]) => event === 'click',
    );
    expect(clickRegistration).toBeTruthy();
    const clickHandler = clickRegistration?.[1] as (event: {
      latlng: { lat: number; lng: number };
    }) => void;
    act(() => {
      clickHandler({ latlng: { lat: 28.6139, lng: 77.209 } });
    });

    expect(await screen.findByLabelText('Latitude')).toHaveValue('28.613900');
    expect(screen.getByLabelText('Longitude')).toHaveValue('77.209000');
    expect(
      screen.getByText('Selected report location'),
    ).toBeInTheDocument();

    const longitudeInput = screen.getByLabelText('Longitude');
    await user.clear(longitudeInput);
    await user.type(longitudeInput, '77.3');
    await user.click(
      screen.getByRole('button', { name: 'Report obstruction here' }),
    );

    expect(
      await screen.findByRole('heading', { name: 'Report an obstruction' }),
    ).toBeInTheDocument();
    expect(
      await screen.findByText(
        'Coordinates were filled from the map. Check or adjust them before you submit.',
      ),
    ).toBeInTheDocument();
    expect(screen.getByLabelText('Latitude')).toHaveValue('28.613900');
    expect(screen.getByLabelText('Longitude')).toHaveValue('77.300000');
    expect(screen.getByLabelText('Category')).toBeInTheDocument();
    expect(screen.getByLabelText('Photographs')).toBeInTheDocument();
  });

  it('resets the map view when Reset map is clicked', async () => {
    const user = userEvent.setup();
    renderApp(['/map']);
    await screen.findByText('2 obstructions in view');
    await user.click(screen.getByRole('button', { name: 'Reset map' }));
    expect(mapMock.setView).toHaveBeenCalledWith([22.9734, 78.6569], 5);
  });
});
