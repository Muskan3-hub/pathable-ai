import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { vi } from 'vitest';
import App from '../app/App';
import { AuthProvider } from '../features/auth/AuthContext';
import type { User } from '../features/auth/types';
import { apiClient } from '../lib/api/client';

export const testUser: User = {
  id: '00000000-0000-0000-0000-000000000001',
  full_name: 'Test User',
  email: 'test@example.com',
  is_active: true,
  role: 'user',
  created_at: '2026-01-02T03:04:05+00:00',
  updated_at: '2026-01-02T03:04:05+00:00',
};

export type MockedApiClient = {
  get: ReturnType<typeof vi.fn>;
  post: ReturnType<typeof vi.fn>;
  put?: ReturnType<typeof vi.fn>;
  patch: ReturnType<typeof vi.fn>;
  delete: ReturnType<typeof vi.fn>;
};

export function mockedClient(): MockedApiClient {
  return apiClient as unknown as MockedApiClient;
}

export function axiosError(status: number, detail?: string) {
  return {
    isAxiosError: true,
    response: {
      status,
      data: detail ? { detail } : {},
    },
  };
}

function healthResponses(url: string) {
  if (url === '/health') {
    return { data: { status: 'ok', service: 'PathAble AI API', version: '0.1.0' } };
  }
  if (url === '/ready') {
    return {
      data: {
        status: 'ready',
        checks: { database: 'ok', postgis: 'ok', postgis_version: '3.5.0' },
      },
    };
  }
  return null;
}

export function defaultAiCapabilities() {
  return {
    available: true,
    unavailable_reason: null,
    model: {
      name: 'yolo11n',
      version: '8.4.251',
      license: 'AGPL-3.0',
      source: 'https://github.com/ultralytics/assets/releases/tag/v8.3.0',
      weights_file: 'yolo11n.pt',
      weights_sha256: null,
      confidence_threshold: 0.35,
      image_size: 640,
    },
    classes: [
      {
        key: 'potholes',
        label: 'Potholes',
        description: 'Holes or broken road surface.',
        status: 'requires_training',
        note: 'COCO weights do not detect potholes.',
        model_labels: [],
      },
      {
        key: 'vehicles_blocking_footpaths',
        label: 'Vehicles Blocking Footpaths',
        description: 'Vehicles parked on a footpath.',
        status: 'supported',
        note: 'The model detects several vehicle types.',
        model_labels: ['bus', 'car'],
      },
    ],
  };
}

export function mockAuthenticated(user: User = testUser) {
  mockedClient().get.mockImplementation(
    async (url: string, config?: { params?: Record<string, unknown> }) => {
      if (url === '/api/v1/auth/me') {
        return { data: user };
      }
      const health = healthResponses(url);
      if (health) {
        return health;
      }
      if (url === '/api/v1/ai/capabilities') {
        return { data: defaultAiCapabilities() };
      }
      if (/^\/api\/v1\/reports\/[^/]+\/verifications$/.test(url)) {
        return { data: [] };
      }
      if (url === '/api/v1/reports/duplicates') {
        return {
          data: {
            category_id: String(config?.params?.category_id ?? ''),
            latitude: Number(config?.params?.latitude ?? 0),
            longitude: Number(config?.params?.longitude ?? 0),
            radius_m: 50,
            time_window_hours: 72,
            items: [],
          },
        };
      }
      if (url === '/api/v1/reports/mine') {
        return { data: { items: [], page: 1, page_size: 1, total: 0, pages: 0 } };
      }
      if (url === '/api/v1/routes/history') {
        return { data: [] };
      }
      if (url === '/api/v1/notifications/unread-count') {
        return { data: { unread_count: 0 } };
      }
      throw new Error(`Unexpected GET ${url}`);
    },
  );
}

export function mockGuest() {
  mockedClient().get.mockImplementation(async (url: string) => {
    if (url === '/api/v1/auth/me') {
      throw axiosError(401);
    }
    const health = healthResponses(url);
    if (health) {
      return health;
    }
    throw new Error(`Unexpected GET ${url}`);
  });
}

export function resetMocks() {
  const client = mockedClient();
  client.get.mockReset();
  client.post.mockReset();
  client.put?.mockReset();
  client.patch.mockReset();
  client.delete.mockReset();
}

export function renderApp(initialEntries: string[] = ['/']) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={initialEntries}>
        <AuthProvider>
          <App />
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}
