import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { securityApi } from '../api/client';
import type { QuarantineItem } from '../types';

function formatDate(value: string | null) {
  if (!value) return '-';
  return new Date(value).toLocaleString();
}

export default function AdminSecurity() {
  const [items, setItems] = useState<QuarantineItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const response = await securityApi.quarantine();
      setItems(response.data || []);
    } catch {
      setItems([]);
      toast.error('Quarantine could not be loaded');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const release = async (item: QuarantineItem) => {
    setBusyId(item.version_id);
    try {
      await securityApi.release(item.version_id);
      toast.success('File released');
      await load();
    } catch {
      toast.error('File could not be released');
    } finally {
      setBusyId(null);
    }
  };

  const deleteItem = async (item: QuarantineItem) => {
    if (!window.confirm(`Delete ${item.file_name} permanently?`)) return;
    setBusyId(item.version_id);
    try {
      await securityApi.deleteQuarantined(item.version_id);
      toast.success('Quarantined file deleted');
      await load();
    } catch {
      toast.error('Quarantined file could not be deleted');
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div>
      <h1 style={{ fontSize: 24, marginBottom: 16 }}>Security</h1>
      <section style={{ border: '1px solid #e5e7eb', borderRadius: 8, background: '#fff' }}>
        <div style={{ padding: 16, borderBottom: '1px solid #f1f5f9', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <div>
            <h2 style={{ fontSize: 16, margin: 0 }}>Malware quarantine</h2>
            <p style={{ color: '#64748b', margin: '4px 0 0', fontSize: 13 }}>Review files blocked by malware scanning.</p>
          </div>
          <button onClick={load} style={{ padding: '7px 12px', border: '1px solid #d1d5db', borderRadius: 6, background: 'none', cursor: 'pointer', fontSize: 13 }}>
            Refresh
          </button>
        </div>
        {loading ? (
          <p style={{ padding: 16, color: '#94a3b8' }}>Loading quarantine...</p>
        ) : items.length === 0 ? (
          <p style={{ padding: 16, color: '#94a3b8' }}>No quarantined files.</p>
        ) : (
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
            <thead>
              <tr style={{ textAlign: 'left', color: '#64748b', borderBottom: '1px solid #f1f5f9' }}>
                <th style={{ padding: 12 }}>File</th>
                <th style={{ padding: 12 }}>Status</th>
                <th style={{ padding: 12 }}>Scanned</th>
                <th style={{ padding: 12, width: 180 }}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {items.map((item) => (
                <tr key={item.version_id} style={{ borderBottom: '1px solid #f8fafc' }}>
                  <td style={{ padding: 12 }}>
                    <div style={{ fontWeight: 600 }}>{item.file_name}</div>
                    <div style={{ color: '#94a3b8', fontSize: 11 }}>{item.file_id}</div>
                  </td>
                  <td style={{ padding: 12 }}>{item.scan_status}</td>
                  <td style={{ padding: 12 }}>{formatDate(item.scan_at)}</td>
                  <td style={{ padding: 12 }}>
                    <div style={{ display: 'flex', gap: 6 }}>
                      <button onClick={() => release(item)} disabled={busyId === item.version_id} style={{ padding: '5px 9px', border: '1px solid #16a34a', borderRadius: 5, background: '#16a34a', color: '#fff', cursor: 'pointer', fontSize: 12 }}>
                        Release
                      </button>
                      <button onClick={() => deleteItem(item)} disabled={busyId === item.version_id} style={{ padding: '5px 9px', border: '1px solid #dc2626', borderRadius: 5, background: '#dc2626', color: '#fff', cursor: 'pointer', fontSize: 12 }}>
                        Delete
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}
