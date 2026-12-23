import { useQuery } from '@tanstack/react-query';
import axios from 'axios';
import { apiClient } from '../../lib/api/client';

export type HealthResponse = {
  status: string;
  service: string;
  version: string;
};

export type ReadinessChecks = {
  database: string;
  postgis: string;
  postgis_version: string | null;
};

export type ReadyResponse = {
  status: string;
  checks: ReadinessChecks;
};

async function fetchReadiness(): Promise<ReadyResponse> {
  try {
    const { data } = await apiClient.get<ReadyResponse>('/ready');
    return data;
  } catch (error) {
    if (axios.isAxiosError(error) && error.response?.data) {
      return error.response.data as ReadyResponse;
    }
    throw error;
  }
}

export function useSystemStatus() {
  const health = useQuery({
    queryKey: ['system', 'health'],
    queryFn: async () => (await apiClient.get<HealthResponse>('/health')).data,
    refetchInterval: 30_000,
  });

  const readiness = useQuery({
    queryKey: ['system', 'ready'],
    queryFn: fetchReadiness,
    refetchInterval: 30_000,
    retry: false,
  });

  const refetch = () => {
    void health.refetch();
    void readiness.refetch();
  };

  return { health, readiness, refetch };
}
