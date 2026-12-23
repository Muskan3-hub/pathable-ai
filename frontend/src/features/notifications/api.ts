import { apiClient } from '../../lib/api/client';
import type {
  NotificationItem,
  NotificationListResponse,
  NotificationPreferences,
  UnreadCountResponse,
} from './types';

export async function fetchNotifications(): Promise<NotificationListResponse> {
  const { data } = await apiClient.get('/api/v1/notifications');
  return data;
}

export async function fetchUnreadCount(): Promise<UnreadCountResponse> {
  const { data } = await apiClient.get('/api/v1/notifications/unread-count');
  return data;
}

export async function markNotificationRead(id: string): Promise<NotificationItem> {
  const { data } = await apiClient.patch(`/api/v1/notifications/${id}/read`);
  return data;
}

export async function markAllNotificationsRead(): Promise<void> {
  await apiClient.patch('/api/v1/notifications/read-all');
}

export async function deleteNotification(id: string): Promise<void> {
  await apiClient.delete(`/api/v1/notifications/${id}`);
}

export async function fetchNotificationPreferences(): Promise<NotificationPreferences> {
  const { data } = await apiClient.get('/api/v1/notifications/preferences');
  return data;
}

export async function updateNotificationPreferences(
  payload: Partial<NotificationPreferences>,
): Promise<NotificationPreferences> {
  const { data } = await apiClient.patch('/api/v1/notifications/preferences', payload);
  return data;
}