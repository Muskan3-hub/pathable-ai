import { apiClient } from '../../lib/api/client';
import type {
  NetworkStatus,
  RouteHistoryItem,
  RoutePlanRequest,
  RoutePlanResponse,
} from './types';

export type { RoutePlanRequest } from './types';

export async function planRoute(payload: RoutePlanRequest): Promise<RoutePlanResponse> {
  const { data } = await apiClient.post('/api/v1/routes/plan', payload);
  return data;
}

export async function getRoute(routeId: string): Promise<RoutePlanResponse> {
  const { data } = await apiClient.get(`/api/v1/routes/${routeId}`);
  return data;
}

export async function fetchRouteHistory(): Promise<RouteHistoryItem[]> {
  const { data } = await apiClient.get('/api/v1/routes/history');
  return data;
}

export async function fetchNetworkStatus(): Promise<NetworkStatus> {
  const { data } = await apiClient.get('/api/v1/routes/network-status');
  return data;
}