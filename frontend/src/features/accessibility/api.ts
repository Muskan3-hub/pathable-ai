import { apiClient } from '../../lib/api/client';
import type { AccessibilityAssessment } from './types';

export async function fetchAccessibilityAssess(params: {
  latitude: number;
  longitude: number;
  radius_m?: number;
}): Promise<AccessibilityAssessment> {
  const { data } = await apiClient.get<AccessibilityAssessment>(
    '/api/v1/accessibility/assess',
    { params },
  );
  return data;
}

export async function fetchAccessibilityNearby(params: {
  latitude: number;
  longitude: number;
  radius_m?: number;
}): Promise<AccessibilityAssessment> {
  const { data } = await apiClient.get<AccessibilityAssessment>(
    '/api/v1/accessibility/nearby',
    { params },
  );
  return data;
}

export async function fetchAccessibilityArea(params: {
  min_lon: number;
  min_lat: number;
  max_lon: number;
  max_lat: number;
}): Promise<AccessibilityAssessment> {
  const { data } = await apiClient.get<AccessibilityAssessment>(
    '/api/v1/accessibility/area',
    { params },
  );
  return data;
}

export async function fetchAccessibilityFactors(params: {
  latitude: number;
  longitude: number;
  radius_m?: number;
}): Promise<AccessibilityAssessment> {
  const { data } = await apiClient.get<AccessibilityAssessment>(
    '/api/v1/accessibility/factors',
    { params },
  );
  return data;
}

export async function fetchAccessibilityInfrastructure(params: {
  latitude: number;
  longitude: number;
  radius_m?: number;
}): Promise<Record<string, unknown>> {
  const { data } = await apiClient.get<Record<string, unknown>>(
    '/api/v1/accessibility/infrastructure',
    { params },
  );
  return data;
}
