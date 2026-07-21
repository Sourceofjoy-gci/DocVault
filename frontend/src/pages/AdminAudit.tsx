import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { auditApi } from '../api/client';
import type { AuditEntry, AuditListResponse } from '../types';

function formatDate(value: string) {
  return new Date(value).toLocaleString();
}

function cleanFilters(filters: Record<string, string>) {
  return Object.fromEntries(Object.entries(filters).filter(([, value]) => value.trim() !== ''));
}

function userPrimary(entry: AuditEntry) {
  return entry.user_display_name || entry.user_email || entry.user_label || entry.user_id || '-';
}

function resourcePrimary(entry: AuditEntry) {
  return entry.resource_label || entry.resource_type || entry.resource_id || '-';
}

export default function AdminAudit() {
  const [entries, setEntries] = useState<AuditEntry[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [filters, setFilters] = useState({
    user_id: '',
    action: '',
    resource_type: '',
    resource_id: '',
    date_from: '',
    date_to: '',
  });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const response = await auditApi.list({ ...cleanFilters(filters), limit: 100 });
      const body: AuditListResponse = response.data;
      setEntries(body.items || []);
      setTotal(body.total || 0);
    } catch {
      toast.error('Audit entries could not be loaded');
      setEntries([]);
      setTotal(0);
    } finally {
      setLoading(false);
    }
  }, [filters]);

  useEffect(() => {
    load();
  }, [load]);

  const updateFilter = (key: keyof typeof filters, value: string) => {
    setFilters((current) => ({ ...current, [key]: value }));
  };

  const exportCsv = async () => {
    try {
      const response = await auditApi.exportCsv(cleanFilters(filters));
      const url = URL.createObjectURL(response.data);
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = 'audit-export.csv';
      anchor.click();
      URL.revokeObjectURL(url);
    } catch {
      toast.error('Audit export failed');
    }
  };

  return (
    <div>
      <h1 style={{ fontSize: 24, marginBottom: 16 }}>Audit</h1>
      <section style={{ border: '1px solid #e5e7eb', borderRadius: 8, background: '#fff' }}>
        <div style={{ padding: 16, borderBottom: '1px solid #f1f5f9' }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: 10 }}>
            <input placeholder="User ID" value={filters.user_id} onChange={(event) => updateFilter('user_id', event.target.value)} style={{ padding: '8px 10px', border: '1px solid #d1d5db', borderRadius: 6 }} />
            <input placeholder="Action" value={filters.action} onChange={(event) => updateFilter('action', event.target.value)} style={{ padding: '8px 10px', border: '1px solid #d1d5db', borderRadius: 6 }} />
            <input placeholder="Resource type" value={filters.resource_type} onChange={(event) => updateFilter('resource_type', event.target.value)} style={{ padding: '8px 10px', border: '1px solid #d1d5db', borderRadius: 6 }} />
            <input placeholder="Resource ID" value={filters.resource_id} onChange={(event) => updateFilter('resource_id', event.target.value)} style={{ padding: '8px 10px', border: '1px solid #d1d5db', borderRadius: 6 }} />
            <input type="datetime-local" value={filters.date_from} onChange={(event) => updateFilter('date_from', event.target.value)} style={{ padding: '8px 10px', border: '1px solid #d1d5db', borderRadius: 6 }} />
            <input type="datetime-local" value={filters.date_to} onChange={(event) => updateFilter('date_to', event.target.value)} style={{ padding: '8px 10px', border: '1px solid #d1d5db', borderRadius: 6 }} />
          </div>
          <div style={{ display: 'flex', gap: 8, marginTop: 12, alignItems: 'center' }}>
            <button onClick={load} style={{ padding: '7px 12px', border: '1px solid #2563eb', borderRadius: 6, background: '#2563eb', color: '#fff', cursor: 'pointer', fontSize: 13 }}>
              Apply
            </button>
            <button onClick={exportCsv} style={{ padding: '7px 12px', border: '1px solid #d1d5db', borderRadius: 6, background: 'none', cursor: 'pointer', fontSize: 13 }}>
              Export CSV
            </button>
            <span style={{ color: '#64748b', fontSize: 13 }}>{total} entries</span>
          </div>
        </div>
        {loading ? (
          <p style={{ padding: 16, color: '#94a3b8' }}>Loading audit entries...</p>
        ) : entries.length === 0 ? (
          <p style={{ padding: 16, color: '#94a3b8' }}>No audit entries found.</p>
        ) : (
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
            <thead>
              <tr style={{ textAlign: 'left', color: '#64748b', borderBottom: '1px solid #f1f5f9' }}>
                <th style={{ padding: 12 }}>Action</th>
                <th style={{ padding: 12 }}>User</th>
                <th style={{ padding: 12 }}>Resource</th>
                <th style={{ padding: 12 }}>IP</th>
                <th style={{ padding: 12 }}>Created</th>
              </tr>
            </thead>
            <tbody>
              {entries.map((entry) => (
                <tr key={entry.id} style={{ borderBottom: '1px solid #f8fafc' }}>
                  <td style={{ padding: 12, fontWeight: 600 }}>{entry.action}</td>
                  <td style={{ padding: 12 }}>
                    <div style={{ fontWeight: 600, color: '#334155' }}>{userPrimary(entry)}</div>
                    {entry.user_email && entry.user_display_name && entry.user_email !== entry.user_display_name ? (
                      <div style={{ color: '#64748b', fontSize: 12 }}>{entry.user_email}</div>
                    ) : null}
                    {entry.user_id ? (
                      <div style={{ color: '#94a3b8', fontSize: 11 }}>{entry.user_id}</div>
                    ) : null}
                  </td>
                  <td style={{ padding: 12 }}>
                    <div style={{ fontWeight: 600, color: '#334155' }}>{resourcePrimary(entry)}</div>
                    <div style={{ color: '#64748b', fontSize: 12 }}>{entry.resource_type || 'resource'}</div>
                    <div style={{ color: '#94a3b8', fontSize: 11 }}>{entry.resource_id || '-'}</div>
                  </td>
                  <td style={{ padding: 12, color: '#64748b' }}>{entry.ip_address || '-'}</td>
                  <td style={{ padding: 12, color: '#64748b' }}>{formatDate(entry.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}
