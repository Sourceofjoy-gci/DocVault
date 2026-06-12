import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { webhooksApi } from '../api/client';
import type { WebhookDelivery, WebhookEndpoint } from '../types';

export default function WebhookSettings() {
  const [webhooks, setWebhooks] = useState<WebhookEndpoint[]>([]);
  const [deliveries, setDeliveries] = useState<WebhookDelivery[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [url, setUrl] = useState('');
  const [events, setEvents] = useState('file.created,comment.created');
  const [secret, setSecret] = useState('');
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const response = await webhooksApi.list();
      const items: WebhookEndpoint[] = response.data || [];
      setWebhooks(items);
      if (!selectedId && items.length > 0) setSelectedId(items[0].id);
    } catch {
      setWebhooks([]);
      toast.error('Webhooks could not be loaded');
    } finally {
      setLoading(false);
    }
  }, [selectedId]);

  const loadDeliveries = useCallback(async () => {
    if (!selectedId) {
      setDeliveries([]);
      return;
    }
    try {
      const response = await webhooksApi.deliveries(selectedId);
      setDeliveries(response.data || []);
    } catch {
      setDeliveries([]);
    }
  }, [selectedId]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    loadDeliveries();
  }, [loadDeliveries]);

  const createWebhook = async () => {
    const trimmedUrl = url.trim();
    if (!trimmedUrl) return;
    try {
      const parsedEvents = events.split(',').map((event) => event.trim()).filter(Boolean);
      await webhooksApi.create({ url: trimmedUrl, events: parsedEvents, secret: secret.trim() || null });
      setUrl('');
      setSecret('');
      toast.success('Webhook created');
      await load();
    } catch {
      toast.error('Webhook could not be created');
    }
  };

  const toggle = async (webhook: WebhookEndpoint) => {
    try {
      await webhooksApi.update(webhook.id, { is_active: !webhook.is_active });
      await load();
    } catch {
      toast.error('Webhook could not be updated');
    }
  };

  const testWebhook = async (webhook: WebhookEndpoint) => {
    try {
      await webhooksApi.test(webhook.id);
      toast.success('Test delivery queued');
      setSelectedId(webhook.id);
      await loadDeliveries();
    } catch {
      toast.error('Test delivery could not be queued');
    }
  };

  const retry = async (delivery: WebhookDelivery) => {
    try {
      await webhooksApi.retry(delivery.id);
      toast.success('Delivery retried');
      await loadDeliveries();
    } catch {
      toast.error('Delivery could not be retried');
    }
  };

  const remove = async (webhook: WebhookEndpoint) => {
    if (!window.confirm('Delete this webhook?')) return;
    try {
      await webhooksApi.delete(webhook.id);
      if (selectedId === webhook.id) setSelectedId(null);
      toast.success('Webhook deleted');
      await load();
    } catch {
      toast.error('Webhook could not be deleted');
    }
  };

  return (
    <div>
      <div style={{ marginBottom: 16 }}>
        <h1 style={{ margin: 0, fontSize: 24 }}>Webhooks</h1>
        <p style={{ margin: '4px 0 0', color: '#64748b', fontSize: 13 }}>Outbound signed event notifications for integrations.</p>
      </div>

      <section style={{ border: '1px solid #e5e7eb', borderRadius: 8, background: '#fff', padding: 14, marginBottom: 16 }}>
        <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) minmax(0, 1fr) minmax(0, 180px) 110px', gap: 8 }}>
          <input value={url} onChange={(event) => setUrl(event.target.value)} placeholder="https://example.com/webhook" style={{ padding: '8px 10px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 13 }} />
          <input value={events} onChange={(event) => setEvents(event.target.value)} placeholder="events" style={{ padding: '8px 10px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 13 }} />
          <input value={secret} onChange={(event) => setSecret(event.target.value)} placeholder="secret" style={{ padding: '8px 10px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 13 }} />
          <button onClick={createWebhook} style={{ padding: '8px 12px', border: 'none', borderRadius: 6, background: '#2563eb', color: '#fff', cursor: 'pointer', fontSize: 13 }}>
            Create
          </button>
        </div>
      </section>

      <section style={{ border: '1px solid #e5e7eb', borderRadius: 8, background: '#fff', overflow: 'hidden', marginBottom: 16 }}>
        {loading ? (
          <p style={{ padding: 14, color: '#94a3b8' }}>Loading webhooks...</p>
        ) : webhooks.length === 0 ? (
          <p style={{ padding: 14, color: '#94a3b8' }}>No webhooks configured.</p>
        ) : (
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
            <thead>
              <tr style={{ textAlign: 'left', color: '#64748b', borderBottom: '1px solid #f1f5f9' }}>
                <th style={{ padding: 12 }}>URL</th>
                <th style={{ padding: 12 }}>Events</th>
                <th style={{ padding: 12 }}>Status</th>
                <th style={{ padding: 12, width: 250 }}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {webhooks.map((webhook) => (
                <tr key={webhook.id} style={{ borderBottom: '1px solid #f8fafc' }}>
                  <td style={{ padding: 12, wordBreak: 'break-all' }}>{webhook.url}</td>
                  <td style={{ padding: 12 }}>{webhook.events.join(', ')}</td>
                  <td style={{ padding: 12 }}>{webhook.is_active ? 'active' : 'inactive'}</td>
                  <td style={{ padding: 12 }}>
                    <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                      <button onClick={() => setSelectedId(webhook.id)} style={{ padding: '5px 9px', border: '1px solid #d1d5db', borderRadius: 5, background: '#fff', cursor: 'pointer', fontSize: 12 }}>History</button>
                      <button onClick={() => testWebhook(webhook)} style={{ padding: '5px 9px', border: '1px solid #2563eb', borderRadius: 5, background: '#2563eb', color: '#fff', cursor: 'pointer', fontSize: 12 }}>Test</button>
                      <button onClick={() => toggle(webhook)} style={{ padding: '5px 9px', border: '1px solid #d1d5db', borderRadius: 5, background: '#fff', cursor: 'pointer', fontSize: 12 }}>{webhook.is_active ? 'Disable' : 'Enable'}</button>
                      <button onClick={() => remove(webhook)} style={{ padding: '5px 9px', border: '1px solid #dc2626', borderRadius: 5, background: '#dc2626', color: '#fff', cursor: 'pointer', fontSize: 12 }}>Delete</button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <section style={{ border: '1px solid #e5e7eb', borderRadius: 8, background: '#fff', padding: 14 }}>
        <h2 style={{ margin: '0 0 10px', fontSize: 16 }}>Delivery History</h2>
        {deliveries.length === 0 ? (
          <p style={{ color: '#94a3b8' }}>No deliveries for the selected webhook.</p>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            {deliveries.map((delivery) => (
              <div key={delivery.id} style={{ display: 'grid', gridTemplateColumns: '1fr 100px 90px 70px', gap: 8, alignItems: 'center', borderTop: '1px solid #f1f5f9', paddingTop: 8 }}>
                <div>
                  <div style={{ fontWeight: 600 }}>{delivery.event_type}</div>
                  <div style={{ color: '#94a3b8', fontSize: 11 }}>{delivery.signature.slice(0, 18)}</div>
                </div>
                <span>{delivery.status}</span>
                <span>{delivery.attempt_count} attempts</span>
                <button onClick={() => retry(delivery)} style={{ padding: '5px 9px', border: '1px solid #d1d5db', borderRadius: 5, background: '#fff', cursor: 'pointer', fontSize: 12 }}>Retry</button>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
