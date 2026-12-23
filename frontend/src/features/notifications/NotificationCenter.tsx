import { useCallback, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  deleteNotification,
  fetchNotificationPreferences,
  fetchNotifications,
  fetchUnreadCount,
  markAllNotificationsRead,
  markNotificationRead,
  updateNotificationPreferences,
} from './api';
import type { NotificationItem, NotificationPreferences } from './types';

export function NotificationCenter() {
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showPreferences, setShowPreferences] = useState(false);
  const [preferences, setPreferences] = useState<NotificationPreferences | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);

  const refreshCount = useCallback(async () => {
    try {
      const response = await fetchUnreadCount();
      setUnreadCount(response.unread_count);
    } catch {
      // Keep the last known count.
    }
  }, []);

  const refreshList = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await fetchNotifications();
      setItems(response.items);
      setUnreadCount(response.unread_count);
    } catch {
      setError('Could not load notifications.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshCount();
    const interval = window.setInterval(() => {
      if (document.visibilityState === 'visible') {
        void refreshCount();
      }
    }, 30000);
    return () => window.clearInterval(interval);
  }, [refreshCount]);

  useEffect(() => {
    if (open) {
      void refreshList();
    }
  }, [open, refreshList]);

  useEffect(() => {
    function handleClick(event: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setOpen(false);
        setShowPreferences(false);
      }
    }
    document.addEventListener('mousedown', handleClick);
    return () => document.removeEventListener('mousedown', handleClick);
  }, []);

  async function handleMarkRead(notification: NotificationItem) {
    if (notification.is_read) {
      return;
    }
    try {
      const updated = await markNotificationRead(notification.id);
      setItems((current) =>
        current.map((item) => (item.id === updated.id ? updated : item)),
      );
      setUnreadCount((count) => Math.max(0, count - 1));
    } catch {
      setError('Could not update notification.');
    }
  }

  async function handleMarkAllRead() {
    try {
      await markAllNotificationsRead();
      setItems((current) => current.map((item) => ({ ...item, is_read: true })));
      setUnreadCount(0);
    } catch {
      setError('Could not update notifications.');
    }
  }

  async function handleDelete(id: string) {
    try {
      await deleteNotification(id);
      setItems((current) => current.filter((item) => item.id !== id));
      void refreshCount();
    } catch {
      setError('Could not delete notification.');
    }
  }

  async function loadPreferences() {
    try {
      const prefs = await fetchNotificationPreferences();
      setPreferences(prefs);
      setShowPreferences(true);
    } catch {
      setError('Could not load preferences.');
    }
  }

  async function savePreferences(patch: Partial<NotificationPreferences>) {
    try {
      const prefs = await updateNotificationPreferences(patch);
      setPreferences(prefs);
    } catch {
      setError('Could not save preferences.');
    }
  }

  return (
    <div className="relative" ref={containerRef}>
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-label="Notifications"
        className="relative rounded-md p-2 text-slate-600 transition-colors hover:bg-slate-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500"
      >
        <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
          <path d="M15 17h5l-1.4-1.4A2 2 0 0 1 18 14.2V11a6 6 0 1 0-12 0v3.2a2 2 0 0 1-.6 1.4L4 17h5" strokeLinecap="round" />
          <path d="M9 17a3 3 0 0 0 6 0" strokeLinecap="round" />
        </svg>
        {unreadCount > 0 && (
          <span className="absolute right-1 top-1 inline-flex min-h-4 min-w-4 items-center justify-center rounded-full bg-red-600 px-1 text-[10px] font-semibold text-white">
            {unreadCount > 99 ? '99+' : unreadCount}
          </span>
        )}
      </button>

      {open && (
        <div className="absolute right-0 z-40 mt-2 w-96 max-w-[calc(100vw-2rem)] rounded-xl border border-slate-200 bg-white p-3 shadow-lg">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-slate-900">Notifications</h2>
            <div className="flex gap-2">
              <button type="button" onClick={handleMarkAllRead} className="text-xs text-sky-700 hover:underline">
                Mark all read
              </button>
              <button type="button" onClick={loadPreferences} className="text-xs text-slate-600 hover:underline">
                Preferences
              </button>
            </div>
          </div>

          {error && <p className="mt-2 text-xs text-red-600">{error}</p>}

          {showPreferences && preferences && (
            <div className="mt-3 space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={preferences.nearby_obstruction_alerts}
                  onChange={(event) =>
                    void savePreferences({ nearby_obstruction_alerts: event.target.checked })
                  }
                />
                Nearby obstruction alerts
              </label>
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={preferences.high_severity_alerts}
                  onChange={(event) =>
                    void savePreferences({ high_severity_alerts: event.target.checked })
                  }
                />
                High-severity alerts
              </label>
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={preferences.route_change_alerts}
                  onChange={(event) =>
                    void savePreferences({ route_change_alerts: event.target.checked })
                  }
                />
                Route-change alerts
              </label>
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={preferences.verification_updates}
                  onChange={(event) =>
                    void savePreferences({ verification_updates: event.target.checked })
                  }
                />
                Verification updates
              </label>
            </div>
          )}

          <div className="mt-3 max-h-96 space-y-2 overflow-y-auto">
            {loading && <p className="text-xs text-slate-500">Loading…</p>}
            {!loading && items.length === 0 && (
              <p className="text-xs text-slate-500">No notifications.</p>
            )}
            {items.map((notification) => (
              <div
                key={notification.id}
                className={`rounded-lg border p-3 text-xs ${
                  notification.is_read ? 'border-slate-200 bg-white' : 'border-sky-200 bg-sky-50'
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="font-semibold text-slate-900">{notification.title}</p>
                    <p className="mt-1 text-slate-600">{notification.description}</p>
                    <p className="mt-1 text-[10px] uppercase tracking-wide text-slate-400">
                      {notification.category.replace(/_/g, ' ')}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => void handleDelete(notification.id)}
                    className="text-slate-400 hover:text-red-600"
                    aria-label="Delete notification"
                  >
                    ×
                  </button>
                </div>
                <div className="mt-2 flex flex-wrap gap-2">
                  {!notification.is_read && (
                    <button
                      type="button"
                      onClick={() => void handleMarkRead(notification)}
                      className="text-sky-700 hover:underline"
                    >
                      Mark read
                    </button>
                  )}
                  {notification.report_id && (
                    <Link to={`/reports/${notification.report_id}`} className="text-sky-700 hover:underline">
                      View report
                    </Link>
                  )}
                  {notification.route_plan_id && (
                    <Link to="/routes" className="text-sky-700 hover:underline">
                      View route
                    </Link>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}