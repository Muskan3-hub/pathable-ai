import { apiClient } from '../../lib/api/client';
import type {
  GeocodeSearchResponse,
  MapObstructionList,
  MapObstructionParams,
  NearbyObstructionList,
  NearbyObstructionParams,
} from './types';

export async function fetchMapObstructions(
  params: MapObstructionParams,
): Promise<MapObstructionList> {
  const { data } = await apiClient.get<MapObstructionList>(
    '/api/v1/map/obstructions',
    { params },
  );
  return data;
}

export async function fetchNearbyObstructions(
  params: NearbyObstructionParams,
): Promise<NearbyObstructionList> {
  const { data } = await apiClient.get<NearbyObstructionList>(
    '/api/v1/map/nearby',
    {
      params: {
        lat: params.latitude,
        lon: params.longitude,
        radius_m: params.radius_m,
        category_id: params.category_id,
        severity: params.severity,
        status: params.status,
        active_only: params.active_only,
        page: params.page,
        page_size: params.page_size,
      },
    },
  );
  return data;
}

export async function searchLocations(
  query: string,
  limit = 5,
): Promise<GeocodeSearchResponse> {
  const { data } = await apiClient.get<GeocodeSearchResponse>(
    '/api/v1/geocoding/search',
    { params: { q: query, limit } },
  );
  return data;
}
