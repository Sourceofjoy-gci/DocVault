import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { dispositionApi } from '../api/client';
import type { DispositionRecord } from '../types';

function formatDate(value: string | null) {
  if (!value) return '-';
  return new Date(value).toLocaleString();
}

function statusStyle(status: DispositionRecord['status']) {
  if (status === 'approved') return { background: '#dcfce7', color: '#166534' };
  if (status === 'completed') return { background: '#dbeafe', color: '#1d4ed8' };
  if (status === 'rejected') return { background: '#fee2e2', color: '#b91c1c' };
  return { background: '#fef3c7', color: '#92400e' };
}

export default function AdminDisposition() {
  const [items, setItems] = useState<DispositionRecord[]>([]);
  const [loading, setLoading] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [generating, setGenerating] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const response = await dispositionApi.queue();
      setItems(response.data || []);
    } catch {
      setItems([]);
      toast.error('Disposition queue could not be loaded');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const generate = async () => {
    setGenerating(true);
    try {
      const response = await dispositionApi.generate();
      const count = Array.isArray(response.data) ? response.data.length : 0;
      toast.success(count === 1 ? '1 record queued' : `${count} records queued`);
      await load();
    } catch {
      toast.error('Disposition queue could not be generated');
    } finally {
      setGenerating(false);
    }
  };

  const approve = async (item: DispositionRecord) => {
    const reason = window.prompt('Approval reason', item.reason || '');
    if (reason === null) return;
    setBusyId(item.id);
    try {
      await dispositionApi.approve(item.id, reason);
      toast.success('Disposition approved');
      await load();
    } catch {
      toast.error('Disposition could not be approved');
    } finally {
      setBusyId(null);
    }
  };

  const reject = async (item: DispositionRecord) => {
    const reason = window.prompt('Rejection reason', item.reason || '');
    if (reason === null) return;
    setBusyId(item.id);
    try {
      await dispositionApi.reject(item.id, reason);
      toast.success('Disposition rejected');
      await load();
    } catch {
      toast.error('Disposition could not be rejected');
    } finally {
      setBusyId(null);
    }
  };

  const complete = async (item: DispositionRecord) => {
    const action = window.prompt('Final action', item.action || 'archive');
    if (!action) return;
    const reason = window.prompt('Completion reason', item.reason || '');
    if (reason === null) return;
    setBusyId(item.id);
    try {
      await dispositionApi.complete(item.id, action, reason);
      toast.success('Disposition completed');
      await load();
    } catch {
      toast.error('Disposition could not be completed');
    } finally {
      setBusyId(null);
    }
  };

  const showCertificate = async (item: DispositionRecord) => {
    setBusyId(item.id);
    try {
      const response = await dispositionApi.certificate(item.id);
      window.alert(JSON.stringify(response.data, null, 2));
    } catch {
      toast.error('Certificate is not available yet');
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, marginBottom: 16 }}>
        <div>
          <h1 style={{ fontSize: 24, margin: 0 }}>Records Disposition</h1>
          <p style={{ color: '#64748b', margin: '4px 0 0', fontSize: 13 }}>Review retention-eligible records before final action.</p>
        </div>
        <div style={{ display: 'flex', gap: 8 }}>
          <button onClick={load} disabled={loading} style={{ padding: '8px 12px', border: '1px solid #d1d5db', borderRadius: 6, background: '#fff', cursor: 'pointer', fontSize: 13 }}>
            Refresh
          </button>
          <button onClick={generate} disabled={generating} style={{ padding: '8px 12px', border: 'none', borderRadius: 6, background: '#2563eb', color: '#fff', cursor: 'pointer', fontSize: 13 }}>
            Generate Queue
          </button>
        </div>
      </div>

      <section style={{ border: '1px solid #e5e7eb', borderRadius: 8, background: '#fff', overflow: 'hidden' }}>
        {loading ? (
          <p style={{ padding: 16, color: '#94a3b8' }}>Loading disposition queue...</p>
        ) : items.length === 0 ? (
          <p style={{ padding: 16, color: '#94a3b8' }}>No records are queued for disposition.</p>
        ) : (
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
            <thead>
              <tr style={{ textAlign: 'left', color: '#64748b', borderBottom: '1px solid #f1f5f9' }}>
                <th style={{ padding: 12 }}>Record</th>
                <th style={{ padding: 12 }}>Action</th>
                <th style={{ padding: 12 }}>Status</th>
                <th style={{ padding: 12 }}>Queued</th>
                <th style={{ padding: 12, width: 280 }}>Review</th>
              </tr>
            </thead>
            <tbody>
              {items.map((item) => {
                const badge = statusStyle(item.status);
                const disabled = busyId === item.id;
                return (
                  <tr key={item.id} style={{ borderBottom: '1px solid #f8fafc' }}>
                    <td style={{ padding: 12 }}>
                      <div style={{ fontWeight: 600 }}>{item.file_id}</div>
                      <div style={{ color: '#94a3b8', fontSize: 11 }}>Category {item.retention_category_id}</div>
                    </td>
                    <td style={{ padding: 12, textTransform: 'capitalize' }}>{item.action}</td>
                    <td style={{ padding: 12 }}>
                      <span style={{ ...badge, padding: '3px 8px', borderRadius: 999, fontSize: 12, fontWeight: 600 }}>{item.status}</span>
                    </td>
                    <td style={{ padding: 12 }}>{formatDate(item.created_at)}</td>
                    <td style={{ padding: 12 }}>
                      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                        {item.status === 'queued' && (
                          <>
                            <button onClick={() => approve(item)} disabled={disabled} style={{ padding: '5px 9px', border: '1px solid #16a34a', borderRadius: 5, background: '#16a34a', color: '#fff', cursor: 'pointer', fontSize: 12 }}>
                              Approve
                            </button>
                            <button onClick={() => reject(item)} disabled={disabled} style={{ padding: '5px 9px', border: '1px solid #dc2626', borderRadius: 5, background: '#dc2626', color: '#fff', cursor: 'pointer', fontSize: 12 }}>
                              Reject
                            </button>
                          </>
                        )}
                        {item.status === 'approved' && (
                          <button onClick={() => complete(item)} disabled={disabled} style={{ padding: '5px 9px', border: '1px solid #2563eb', borderRadius: 5, background: '#2563eb', color: '#fff', cursor: 'pointer', fontSize: 12 }}>
                            Complete
                          </button>
                        )}
                        <button onClick={() => showCertificate(item)} disabled={disabled || !item.certificate} style={{ padding: '5px 9px', border: '1px solid #d1d5db', borderRadius: 5, background: '#fff', color: '#334155', cursor: item.certificate ? 'pointer' : 'not-allowed', fontSize: 12 }}>
                          Certificate
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}
