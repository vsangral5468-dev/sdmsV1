import { useCallback, useEffect, useState } from 'react';
import type { PageKey } from '../types';
import { API_BASE_URL } from '../services/smartdmsApi';

type NotificationItem = {
  id: string;
  task_id?: string | null;
  receipt_id?: string | null;
  notification_type: string;
  title: string;
  body: string;
  created_at: string;
  read_at?: string | null;
};

export function NotificationBell({ token, setPage }: { token: string; setPage: (page: PageKey) => void }) {
  const [items, setItems] = useState<NotificationItem[]>([]);
  const [unread, setUnread] = useState(0);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    if (!token) return;
    try {
      const headers = { Authorization: `Bearer ${token}` };
      const [listResponse, countResponse] = await Promise.all([
        fetch(`${API_BASE_URL}/api/notifications?limit=8`, { headers }),
        fetch(`${API_BASE_URL}/api/notifications/unread-count`, { headers }),
      ]);
      if (!listResponse.ok || !countResponse.ok) return;
      const [list, count] = await Promise.all([listResponse.json(), countResponse.json()]);
      setItems(Array.isArray(list.items) ? list.items : []);
      setUnread(Number(count.unread) || 0);
    } catch {
      // Notification polling is non-blocking; the rest of SmartDMS remains usable.
    }
  }, [token]);

  useEffect(() => {
    const initial = window.setTimeout(() => { void load(); }, 0);
    const timer = window.setInterval(() => { void load(); }, 60_000);
    return () => {
      window.clearTimeout(initial);
      window.clearInterval(timer);
    };
  }, [load]);

  async function markRead(item: NotificationItem) {
    if (!item.read_at) {
      await fetch(`${API_BASE_URL}/api/notifications/${item.id}/read`, {
        method: 'PATCH',
        headers: { Authorization: `Bearer ${token}` },
      });
    }
    setOpen(false);
    if (item.task_id) setPage('Work Tasks');
    else if (item.receipt_id) setPage('Dak Register');
    await load();
  }

  async function markAllRead() {
    setBusy(true);
    try {
      await fetch(`${API_BASE_URL}/api/notifications/read-all`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
      });
      await load();
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="notification-center">
      <button
        className="notification-trigger"
        type="button"
        aria-label={`Notifications, ${unread} unread`}
        aria-expanded={open}
        onClick={() => setOpen(value => !value)}
      >
        <span aria-hidden="true">♢</span>
        {unread > 0 && <b>{unread > 99 ? '99+' : unread}</b>}
      </button>
      {open && (
        <section className="notification-popover" aria-label="Notifications">
          <header>
            <div><strong>Notifications</strong><small>{unread} unread</small></div>
            <button type="button" onClick={() => void markAllRead()} disabled={busy || unread === 0}>Mark all read</button>
          </header>
          {items.length === 0 ? <p className="notification-empty">You're all caught up.</p> : (
            <ul>
              {items.map(item => (
                <li key={item.id}>
                  <button type="button" className={item.read_at ? 'notification-item' : 'notification-item unread'} onClick={() => void markRead(item)}>
                    <strong>{item.title}</strong>
                    <span>{item.body}</span>
                    <small>{new Date(item.created_at).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' })} IST</small>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
    </div>
  );
}
