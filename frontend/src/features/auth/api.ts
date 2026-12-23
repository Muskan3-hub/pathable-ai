import axios from 'axios';
import { apiClient } from '../../lib/api/client';
import type { User } from './types';

export type RegisterPayload = {
  full_name: string;
  email: string;
  password: string;
};

export type LoginPayload = {
  email: string;
  password: string;
};

export type ProfileUpdatePayload = {
  full_name?: string;
  email?: string;
};

export async function registerRequest(payload: RegisterPayload): Promise<User> {
  const { data } = await apiClient.post<User>('/api/v1/auth/register', payload);
  return data;
}

export async function loginRequest(payload: LoginPayload): Promise<User> {
  const { data } = await apiClient.post<User>('/api/v1/auth/login', payload);
  return data;
}

export async function logoutRequest(): Promise<void> {
  await apiClient.post('/api/v1/auth/logout');
}

export async function fetchCurrentUser(): Promise<User> {
  const { data } = await apiClient.get<User>('/api/v1/auth/me');
  return data;
}

export async function updateProfileRequest(
  payload: ProfileUpdatePayload,
): Promise<User> {
  const { data } = await apiClient.patch<User>('/api/v1/users/me', payload);
  return data;
}

export async function deleteAccountRequest(password: string): Promise<void> {
  await apiClient.delete('/api/v1/users/me', { data: { password } });
}

export function getApiErrorMessage(error: unknown, fallback: string): string {
  if (axios.isAxiosError(error)) {
    if (!error.response) {
      return 'Cannot reach the server. Check your connection and try again.';
    }
    const data = error.response.data as { detail?: unknown } | undefined;
    const detail = data?.detail;
    if (typeof detail === 'string') {
      return detail;
    }
    if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0] as { msg?: unknown };
      if (typeof first?.msg === 'string') {
        return first.msg.replace(/^Value error, /, '');
      }
    }
  }
  return fallback;
}
