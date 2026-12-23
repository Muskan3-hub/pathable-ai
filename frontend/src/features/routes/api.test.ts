import { beforeEach, describe, expect, it, vi } from 'vitest';
import { mockedClient } from '../../test/utils';

vi.mock('../../lib/api/client', () => ({
  apiClient: {
    get: vi.fn(),
    post: vi.fn(),
    patch: vi.fn(),
    delete: vi.fn(),
  },
}));

import { planRoute, getRoute, fetchRouteHistory, fetchNetworkStatus } from './api';

describe('routes api', () => {
  beforeEach(() => {
    const client = mockedClient();
    client.get.mockReset();
    client.post.mockReset();
  });

  it('posts a route plan', async () => {
    const payload = {
      origin_latitude: 1,
      origin_longitude: 2,
      destination_latitude: 3,
      destination_longitude: 4,
      mobility_profile: 'general',
      optimization: 'balanced',
      preferences: {
        avoid_stairs: true,
        prefer_ramps: true,
        avoid_steep_inclines: true,
        prefer_smooth_surfaces: true,
        avoid_known_obstructions: true,
      },
    };
    mockedClient().post.mockResolvedValue({ data: { route_id: 'abc' } });
    const result = await planRoute(payload);
    expect(mockedClient().post).toHaveBeenCalledWith('/api/v1/routes/plan', payload);
    expect(result).toEqual({ route_id: 'abc' });
  });

  it('gets a route by id', async () => {
    mockedClient().get.mockResolvedValue({ data: { route_id: 'abc' } });
    const result = await getRoute('abc');
    expect(mockedClient().get).toHaveBeenCalledWith('/api/v1/routes/abc');
    expect(result).toEqual({ route_id: 'abc' });
  });

  it('fetches route history', async () => {
    mockedClient().get.mockResolvedValue({ data: [{ route_id: 'abc' }] });
    const result = await fetchRouteHistory();
    expect(mockedClient().get).toHaveBeenCalledWith('/api/v1/routes/history');
    expect(result).toEqual([{ route_id: 'abc' }]);
  });

  it('fetches network status', async () => {
    mockedClient().get.mockResolvedValue({ data: { available: false } });
    const result = await fetchNetworkStatus();
    expect(mockedClient().get).toHaveBeenCalledWith('/api/v1/routes/network-status');
    expect(result).toEqual({ available: false });
  });
});