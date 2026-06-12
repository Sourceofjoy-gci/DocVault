import { useCallback, useEffect, useMemo, useState } from 'react';
import { notificationsApi } from '../api/client';
import type { Notification } from '../types';

function formatDate(value: string) {
  return new Date(value).toLocaleString();
}

export default function NotificationsMenu() {
  const [open, setOpen] = useState(false);
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const [loading, setLoading] = useState(false);

  const unreadCount = useMemo(
    () => notifications.filter((notification) => !notification.is_read).length,
    [notifications]
  );

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const response = await notificationsApi.list();
      setNotifications(response.data || []);
    } catch {
      setNotifications([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const toggle = async () => {
    const nextOpen = !open;
    setOpen(nextOpen);
    if (nextOpen) await load();
  };

  const markRead = async (id: string) => {
    await notificationsApi.markRead(id);
    setNotifications((current) =>
      current.map((notification) =>
        notification.id === id ? { ...notification, is_read: true, read_at: new Date().toISOString() } : notification
      )
    );
  };

  return (
    <div style={{ position: 'relative' }}>
      <button
        onClick={() => { void toggle(); }}
        style={{
          border: '1px solid #d1d5db',
          background: '#fff',
          borderRadius: 6,
          padding: '6px 10px',
          cursor: 'pointer',
          fontSize: 12,
          color: '#374151',
        }}
      >
        Notifications{unreadCount > 0 ? ` (${unreadCount})` : ''}
      </button>
      {open && (
        <div
          style={{
            position: 'absolute',
            right: 0,
            top: 36,
            width: 320,
            maxHeight: 420,
            overflow: 'auto',
            border: '1px solid #e5e7eb',
            borderRadius: 8,
            background: '#fff',
            boxShadow: '0 16px 40px rgba(15, 23, 42, 0.16)',
            zIndex: 20,
          }}
        >
          <div style={{ padding: '10px 12px', borderBottom: '1px solid #f1f5f9', fontWeight: 600, fontSize: 13 }}>
            Notifications
          </div>
          <div style={{ padding: 12 }}>
            {loading ? (
              <p style={{ color: '#94a3b8', margin: 0 }}>Loading notifications...</p>
            ) : notifications.length === 0 ? (
              <p style={{ color: '#94a3b8', margin: 0 }}>No notifications.</p>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                {notifications.map((notification) => (
                  <div
                    key={notification.id}
                    style={{
                      paddingBottom: 10,
                      borderBottom: '1px solid #f1f5f9',
                      color: notification.is_read ? '#64748b' : '#111827',
                    }}
                  >
                    <div style={{ fontSize: 12, lineHeight: 1.4 }}>{notification.message}</div>
                    <div style={{ fontSize: 11, color: '#94a3b8', marginTop: 4 }}>{formatDate(notification.created_at)}</div>
                    {!notification.is_read && (
                      <button
                        onClick={() => { void markRead(notification.id); }}
                        style={{
                          marginTop: 6,
                          padding: '3px 8px',
                          border: '1px solid #d1d5db',
                          borderRadius: 5,
                          background: 'none',
                          cursor: 'pointer',
                          fontSize: 11,
                        }}
                      >
                        Mark read
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
