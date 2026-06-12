import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { storageApi, workspacesApi } from '../api/client';
import type { StorageQuota, StorageSummary, Workspace } from '../types';

function formatBytes(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
  return `${(bytes / 1024 / 1024 / 1024).toFixed(1)} GB`;
}

export default function AdminStorage() {
  const [summary, setSummary] = useState<StorageSummary | null>(null);
  const [quotas, setQuotas] = useState<StorageQuota[]>([]);
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [workspaceId, setWorkspaceId] = useState('');
  const [limitMb, setLimitMb] = useState(1024);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [summaryResponse, quotaResponse] = await Promise.all([
        storageApi.summary(workspaceId || undefined),
        storageApi.quotas(),
      ]);
      setSummary(summaryResponse.data);
      setQuotas(quotaResponse.data || []);
    } catch {
      setSummary(null);
      setQuotas([]);
      toast.error('Storage data could not be loaded');
    } finally {
      setLoading(false);
    }
  }, [workspaceId]);

  useEffect(() => {
    workspacesApi.list()
      .then((response) => setWorkspaces(response.data.items || response.data || []))
      .catch(() => setWorkspaces([]));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const createQuota = async () => {
    const limitBytes = Math.max(1, Math.round(limitMb * 1024 * 1024));
    try {
      await storageApi.createQuota({
        scope_type: workspaceId ? 'workspace' : 'global',
        scope_id: workspaceId || null,
        limit_bytes: limitBytes,
      });
      toast.success('Storage quota saved');
      await load();
    } catch {
      toast.error('Storage quota could not be saved');
    }
  };

  const updateQuota = async (quota: StorageQuota) => {
    const next = window.prompt('Quota in MB', String(Math.round(quota.limit_bytes / 1024 / 1024)));
    if (!next) return;
    const value = Number(next);
    if (!Number.isFinite(value) || value <= 0) return;
    try {
      await storageApi.updateQuota(quota.id, Math.round(value * 1024 * 1024));
      toast.success('Quota updated');
      await load();
    } catch {
      toast.error('Quota could not be updated');
    }
  };

  const deleteQuota = async (quota: StorageQuota) => {
    if (!window.confirm('Delete this storage quota?')) return;
    try {
      await storageApi.deleteQuota(quota.id);
      toast.success('Quota deleted');
      await load();
    } catch {
      toast.error('Quota could not be deleted');
    }
  };

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, marginBottom: 16 }}>
        <div>
          <h1 style={{ margin: 0, fontSize: 24 }}>Storage</h1>
          <p style={{ margin: '4px 0 0', color: '#64748b', fontSize: 13 }}>Capacity usage and quota enforcement.</p>
        </div>
        <select value={workspaceId} onChange={(event) => setWorkspaceId(event.target.value)} style={{ padding: '8px 10px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 13 }}>
          <option value="">All storage</option>
          {workspaces.map((workspace) => (
            <option key={workspace.id} value={workspace.id}>{workspace.name}</option>
          ))}
        </select>
      </div>

      <section style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))', gap: 10, marginBottom: 16 }}>
        <div style={{ border: '1px solid #e5e7eb', borderRadius: 8, padding: 14, background: '#fff' }}>
          <div style={{ color: '#64748b', fontSize: 12 }}>Used</div>
          <div style={{ fontSize: 24, fontWeight: 700, marginTop: 4 }}>{loading ? '-' : formatBytes(summary?.total_storage_bytes || 0)}</div>
        </div>
        <div style={{ border: '1px solid #e5e7eb', borderRadius: 8, padding: 14, background: '#fff' }}>
          <div style={{ color: '#64748b', fontSize: 12 }}>Files</div>
          <div style={{ fontSize: 24, fontWeight: 700, marginTop: 4 }}>{loading ? '-' : summary?.file_count || 0}</div>
        </div>
      </section>

      <section style={{ border: '1px solid #e5e7eb', borderRadius: 8, background: '#fff', overflow: 'hidden' }}>
        <div style={{ display: 'flex', gap: 8, alignItems: 'center', padding: 14, borderBottom: '1px solid #f1f5f9' }}>
          <div style={{ flex: 1, fontWeight: 700 }}>Quotas</div>
          <input type="number" min={1} value={limitMb} onChange={(event) => setLimitMb(Number(event.target.value))} style={{ width: 110, padding: '7px 9px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 13 }} />
          <span style={{ color: '#64748b', fontSize: 12 }}>MB</span>
          <button onClick={createQuota} style={{ padding: '7px 12px', border: 'none', borderRadius: 6, background: '#2563eb', color: '#fff', cursor: 'pointer', fontSize: 13 }}>
            Save Quota
          </button>
        </div>
        {quotas.length === 0 ? (
          <p style={{ padding: 14, color: '#94a3b8' }}>No quotas configured.</p>
        ) : (
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
            <thead>
              <tr style={{ textAlign: 'left', color: '#64748b', borderBottom: '1px solid #f1f5f9' }}>
                <th style={{ padding: 12 }}>Scope</th>
                <th style={{ padding: 12 }}>Limit</th>
                <th style={{ padding: 12 }}>Updated</th>
                <th style={{ padding: 12, width: 150 }}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {quotas.map((quota) => (
                <tr key={quota.id} style={{ borderBottom: '1px solid #f8fafc' }}>
                  <td style={{ padding: 12 }}>
                    <div style={{ fontWeight: 600 }}>{quota.scope_type}</div>
                    <div style={{ color: '#94a3b8', fontSize: 11 }}>{quota.scope_id || 'global'}</div>
                  </td>
                  <td style={{ padding: 12 }}>{formatBytes(quota.limit_bytes)}</td>
                  <td style={{ padding: 12 }}>{new Date(quota.updated_at).toLocaleString()}</td>
                  <td style={{ padding: 12 }}>
                    <div style={{ display: 'flex', gap: 6 }}>
                      <button onClick={() => updateQuota(quota)} style={{ padding: '5px 9px', border: '1px solid #d1d5db', borderRadius: 5, background: '#fff', cursor: 'pointer', fontSize: 12 }}>
                        Edit
                      </button>
                      <button onClick={() => deleteQuota(quota)} style={{ padding: '5px 9px', border: '1px solid #dc2626', borderRadius: 5, background: '#dc2626', color: '#fff', cursor: 'pointer', fontSize: 12 }}>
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
