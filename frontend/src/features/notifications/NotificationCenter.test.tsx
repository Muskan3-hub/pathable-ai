import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { NotificationCenter } from './NotificationCenter';

vi.mock('./api', () => ({
  fetchNotifications: vi.fn(),
  fetchUnreadCount: vi.fn(),
  markNotificationRead: vi.fn(),
  markAllNotificationsRead: vi.fn(),
  deleteNotification: vi.fn(),
  fetchNotificationPreferences: vi.fn(),
  updateNotificationPreferences: vi.fn(),
}));

import * as api from './api';

function renderCenter() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <NotificationCenter />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('NotificationCenter', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    (api.fetchUnreadCount as any).mockResolvedValue({ unread_count: 2 });
    (api.fetchNotifications as any).mockResolvedValue({
      items: [
        {
          id: 'n1',
          user_id: 'u1',
          category: 'high_severity_obstruction',
          title: 'High-severity obstruction reported',
          description: 'An obstruction report (high severity) is now pending. Event: created.',
          report_id: 'r1',
          route_plan_id: null,
          latitude: 28.6,
          longitude: 77.2,
          is_read: false,
          created_at: '2026-12-23T00:00:00Z',
          read_at: null,
        },
      ],
      total: 1,
      unread_count: 2,
    });
  });

  it('shows unread count and opens the list', async () => {
    const user = userEvent.setup();
    renderCenter();
    expect(await screen.findByText('2')).toBeInTheDocument();
    await user.click(screen.getByLabelText('Notifications'));
    expect(await screen.findByText('High-severity obstruction reported')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'View report' })).toHaveAttribute('href', '/reports/r1');
  });

  it('marks a notification as read', async () => {
    const user = userEvent.setup();
    (api.markNotificationRead as any).mockResolvedValue({
      id: 'n1',
      user_id: 'u1',
      category: 'high_severity_obstruction',
      title: 'High-severity obstruction reported',
      description: 'desc',
      report_id: 'r1',
      route_plan_id: null,
      latitude: 28.6,
      longitude: 77.2,
      is_read: true,
      created_at: '2026-12-23T00:00:00Z',
      read_at: '2026-12-23T00:00:01Z',
    });
    renderCenter();
    await user.click(screen.getByLabelText('Notifications'));
    await user.click(await screen.findByRole('button', { name: 'Mark read' }));
    await waitFor(() => {
      expect(api.markNotificationRead).toHaveBeenCalledWith('n1');
    });
  });

  it('loads preferences', async () => {
    const user = userEvent.setup();
    (api.fetchNotificationPreferences as any).mockResolvedValue({
      nearby_obstruction_alerts: true,
      high_severity_alerts: true,
      route_change_alerts: true,
      verification_updates: true,
      notification_radius_m: 1000,
      mobility_profile_relevance: true,
    });
    renderCenter();
    await user.click(screen.getByLabelText('Notifications'));
    await user.click(screen.getByRole('button', { name: 'Preferences' }));
    expect(await screen.findByText('Nearby obstruction alerts')).toBeInTheDocument();
  });
});