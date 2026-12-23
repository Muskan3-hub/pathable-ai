import { act, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { axiosError, mockAuthenticated, mockedClient, renderApp, resetMocks } from '../../test/utils';

const mapEvents: { click: ((event: { latlng: { lat: number; lng: number } }) => void) | null } = {
  click: null,
};

vi.mock('../../lib/api/client', () => ({
  apiClient: {
    get: vi.fn(),
    post: vi.fn(),
    patch: vi.fn(),
    delete: vi.fn(),
  },
}));

vi.mock('leaflet', () => ({
  default: { divIcon: (options: unknown) => options },
  divIcon: (options: unknown) => options,
}));

vi.mock('react-leaflet', async () => {
  const React = await import('react');
  return {
    MapContainer: ({ children }: { children?: any }) =>
      React.createElement('div', { 'data-testid': 'map-container' }, children),
    TileLayer: () => null,
    Marker: ({ position }: { position: [number, number] }) =>
      React.createElement('div', {
        'data-testid': 'route-marker',
        'data-lat': String(position[0]),
        'data-lng': String(position[1]),
      }),
    Polyline: ({ positions }: { positions: any[] }) =>
      React.createElement('div', { 'data-testid': 'route-polyline', 'data-points': String(positions.length) }),
    useMapEvents: (handlers: { click?: (event: any) => void }) => {
      mapEvents.click = handlers.click ?? null;
      return {};
    },
  };
});

const networkStatus = {
  available: false,
  provider: 'overpass',
  data_source: 'OpenStreetMap (Overpass API)',
  node_count: 0,
  edge_count: 0,
  cached_regions: 0,
  last_updated: null,
  error: null,
};

const routeResponse = {
  route_id: 'route-1',
  status: 'completed',
  origin: { latitude: 28.6, longitude: 77.2 },
  destination: { latitude: 28.7, longitude: 77.3 },
  mobility_profile: 'general',
  optimization: 'balanced',
  data_source: 'OpenStreetMap (Overpass API)',
  retrieved_at: '2026-12-23T00:00:00Z',
  distance_m: 1200,
  duration_seconds: 923,
  accessibility_score: 70,
  confidence_score: 60,
  classification: 'Moderately accessible',
  geometry: { type: 'LineString', coordinates: [[77.2, 28.6], [77.3, 28.7]] },
  segments: [],
  alternatives: [
    {
      label: 'Shortest',
      optimization: 'shortest',
      distance_m: 1200,
      duration_seconds: 923,
      accessibility_score: 70,
      confidence_score: 60,
      classification: 'Moderately accessible',
      geometry: { type: 'LineString', coordinates: [[77.2, 28.6], [77.3, 28.7]] },
      segments: [],
      known_obstacles: [],
      unknown_factors: ['Missing surface data.'],
      warnings: [],
      explanation: 'Shortest route selected.',
    },
    {
      label: 'Most accessible',
      optimization: 'accessible',
      distance_m: 1350,
      duration_seconds: 1038,
      accessibility_score: 85,
      confidence_score: 70,
      classification: 'Accessible',
      geometry: { type: 'LineString', coordinates: [[77.2, 28.6], [77.3, 28.7]] },
      segments: [],
      known_obstacles: [],
      unknown_factors: [],
      warnings: [],
      explanation: 'Most accessible route selected.',
    },
  ],
  known_obstacles: [],
  unknown_factors: ['Missing surface data.'],
  warnings: [],
  explanation: 'Route planned using pedestrian network data.',
};

describe('RoutePlanningPage', () => {
  beforeEach(() => {
    resetMocks();
    mapEvents.click = null;
    mockAuthenticated();
    const client = mockedClient();
    const base = client.get.getMockImplementation();
    client.get.mockImplementation(async (url: string, config?: any) => {
      if (url === '/api/v1/routes/network-status') {
        return { data: networkStatus };
      }
      if (base) {
        return (base as any)(url, config);
      }
      throw new Error(`Unexpected GET ${url}`);
    });
  });

  it('renders the page and network status', async () => {
    renderApp(['/routes']);
    expect(await screen.findByRole('heading', { name: 'Route planning' })).toBeInTheDocument();
    expect(await screen.findByText(/Network: unavailable/)).toBeInTheDocument();
  });

  it('selects origin and destination by map clicks', async () => {
    renderApp(['/routes']);
    await screen.findByRole('heading', { name: 'Route planning' });

    act(() => {
      mapEvents.click?.({ latlng: { lat: 28.6, lng: 77.2 } });
    });
    act(() => {
      mapEvents.click?.({ latlng: { lat: 28.7, lng: 77.3 } });
    });

    expect(screen.getByText('28.60000, 77.20000')).toBeInTheDocument();
    expect(screen.getByText('28.70000, 77.30000')).toBeInTheDocument();
  });

  it('changes mobility profile', async () => {
    const user = userEvent.setup();
    renderApp(['/routes']);
    await screen.findByRole('heading', { name: 'Route planning' });

    const select = screen.getByDisplayValue('General pedestrian');
    await user.selectOptions(select, 'wheelchair');
    expect(select).toHaveValue('wheelchair');
  });

  it('plans a route and switches alternatives', async () => {
    const user = userEvent.setup();
    mockedClient().post.mockResolvedValue({ data: routeResponse });
    renderApp(['/routes']);
    await screen.findByRole('heading', { name: 'Route planning' });

    act(() => {
      mapEvents.click?.({ latlng: { lat: 28.6, lng: 77.2 } });
    });
    act(() => {
      mapEvents.click?.({ latlng: { lat: 28.7, lng: 77.3 } });
    });

    await user.click(screen.getByRole('button', { name: 'Find routes' }));

    expect(await screen.findByText('Shortest — 1.20 km')).toBeInTheDocument();
    expect(await screen.findByText('Most accessible — 1.35 km')).toBeInTheDocument();
    expect(screen.getByText(/Accessibility:/)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Most accessible — 1.35 km' }));
    expect(screen.getByText(/1350 m/)).toBeInTheDocument();
  });

  it('shows a route planning error', async () => {
    const user = userEvent.setup();
    mockedClient().post.mockRejectedValue(axiosError(400, 'No pedestrian network data available for this area.'));
    renderApp(['/routes']);
    await screen.findByRole('heading', { name: 'Route planning' });

    act(() => {
      mapEvents.click?.({ latlng: { lat: 28.6, lng: 77.2 } });
    });
    act(() => {
      mapEvents.click?.({ latlng: { lat: 28.7, lng: 77.3 } });
    });

    await user.click(screen.getByRole('button', { name: 'Find routes' }));
    expect(await screen.findByText('No pedestrian network data available for this area.')).toBeInTheDocument();
  });

  it('requires origin and destination before planning', async () => {
    const user = userEvent.setup();
    renderApp(['/routes']);
    await screen.findByRole('heading', { name: 'Route planning' });
    await user.click(screen.getByRole('button', { name: 'Find routes' }));
    expect(await screen.findByText('Enter and resolve both source and destination.')).toBeInTheDocument();
  });
});