import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { backupsApi } from '../api/client';
import type { BackupJob } from '../types';

function formatDate(value: string | null) {
  return value ? new Date(value).toLocaleString() : '-';
}

function badge(status: string) {
  if (status === 'completed') return { background: '#dcfce7', color: '#166534' };
  if (status === 'queued' || status === 'running') return { background: '#dbeafe', color: '#1d4ed8' };
  return { background: '#fee2e2', color: '#b91c1c' };
}

export default function AdminBackups() {
  const [jobs, setJobs] = useState<BackupJob[]>([]);
  const [label, setLabel] = useState('nightly');
  const [includeMinio, setIncludeMinio] = useState(true);
  const [target, setTarget] = useState('production');
  const [loading, setLoading] = useState(false);
  const [workingId, setWorkingId] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const response = await backupsApi.jobs();
      setJobs(response.data || []);
    } catch {
      toast.error('Backup jobs could not be loaded');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const createBackup = async () => {
    setLoading(true);
    try {
      const response = await backupsApi.create({ label: label.trim() || null, include_minio: includeMinio });
      setJobs((current) => [response.data, ...current]);
      toast.success('Backup queued');
    } catch {
      toast.error('Backup could not be queued');
    } finally {
      setLoading(false);
    }
  };

  const restore = async (job: BackupJob, dryRun: boolean) => {
    setWorkingId(job.id);
    try {
      const response = await backupsApi.restore(job.id, { dry_run: dryRun, target: target.trim() || 'production' });
      setJobs((current) => [response.data, ...current]);
      toast.success(dryRun ? 'Restore dry run completed' : 'Restore queued');
    } catch {
      toast.error('Restore request failed');
    } finally {
      setWorkingId(null);
    }
  };

  const backups = jobs.filter((job) => job.operation === 'backup');

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12, alignItems: 'center', marginBottom: 16 }}>
        <div>
          <h1 style={{ margin: 0, fontSize: 24 }}>Backups</h1>
          <p style={{ margin: '4px 0 0', color: '#64748b', fontSize: 13 }}>Database snapshots, MinIO manifests, and restore operations.</p>
        </div>
        <button onClick={load} disabled={loading} style={{ padding: '8px 12px', border: '1px solid #d1d5db', borderRadius: 6, background: '#fff', cursor: loading ? 'default' : 'pointer', fontSize: 13 }}>
          Refresh
        </button>
      </div>

      <section style={{ border: '1px solid #e5e7eb', borderRadius: 8, background: '#fff', padding: 14, marginBottom: 16 }}>
        <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) 140px 130px', gap: 8, alignItems: 'center' }}>
          <input value={label} onChange={(event) => setLabel(event.target.value)} placeholder="Backup label" style={{ padding: '8px 10px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 13 }} />
          <label style={{ display: 'flex', alignItems: 'center', gap: 7, color: '#334155', fontSize: 13 }}>
            <input type="checkbox" checked={includeMinio} onChange={(event) => setIncludeMinio(event.target.checked)} />
            Include MinIO
          </label>
          <button onClick={createBackup} disabled={loading} style={{ padding: '8px 12px', border: 'none', borderRadius: 6, background: '#2563eb', color: '#fff', cursor: loading ? 'default' : 'pointer', fontSize: 13 }}>
            Queue backup
          </button>
        </div>
      </section>

      <section style={{ border: '1px solid #e5e7eb', borderRadius: 8, background: '#fff', padding: 14, marginBottom: 16 }}>
        <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) 180px', gap: 8, alignItems: 'center' }}>
          <select value={target} onChange={(event) => setTarget(event.target.value)} style={{ padding: '8px 10px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 13 }}>
            <option value="production">production</option>
            <option value="staging">staging</option>
            <option value="sandbox">sandbox</option>
          </select>
          <span style={{ color: '#64748b', fontSize: 13 }}>{backups.length} restorable backups</span>
        </div>
      </section>

      <section style={{ border: '1px solid #e5e7eb', borderRadius: 8, background: '#fff', overflow: 'hidden' }}>
        {loading && jobs.length === 0 ? (
          <p style={{ padding: 14, color: '#94a3b8' }}>Loading backup jobs...</p>
        ) : jobs.length === 0 ? (
          <p style={{ padding: 14, color: '#94a3b8' }}>No backup jobs yet.</p>
        ) : (
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
            <thead>
              <tr style={{ textAlign: 'left', color: '#64748b', borderBottom: '1px solid #f1f5f9' }}>
                <th style={{ padding: 12 }}>Operation</th>
                <th style={{ padding: 12 }}>Status</th>
                <th style={{ padding: 12 }}>Created</th>
                <th style={{ padding: 12 }}>Manifest</th>
                <th style={{ padding: 12, width: 210 }}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {jobs.map((job) => {
                const styles = badge(job.status);
                const manifest = job.manifest || {};
                const database = manifest.database as Record<string, unknown> | undefined;
                const minio = manifest.minio as Record<string, unknown> | undefined;
                return (
                  <tr key={job.id} style={{ borderBottom: '1px solid #f8fafc' }}>
                    <td style={{ padding: 12 }}>
                      <div style={{ fontWeight: 700 }}>{job.operation}</div>
                      {job.source_backup_id && <div style={{ color: '#94a3b8', fontSize: 11 }}>{job.source_backup_id.slice(0, 8)}</div>}
                    </td>
                    <td style={{ padding: 12 }}>
                      <span style={{ ...styles, padding: '3px 8px', borderRadius: 999, fontSize: 12, fontWeight: 700 }}>{job.status}</span>
                    </td>
                    <td style={{ padding: 12, color: '#64748b' }}>{formatDate(job.created_at)}</td>
                    <td style={{ padding: 12, color: '#64748b' }}>
                      <div>DB {database?.included ? 'included' : 'skipped'}</div>
                      <div>MinIO {minio?.included ? 'included' : 'skipped'}</div>
                    </td>
                    <td style={{ padding: 12 }}>
                      {job.operation === 'backup' ? (
                        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                          <button onClick={() => restore(job, true)} disabled={workingId === job.id} style={{ padding: '5px 9px', border: '1px solid #d1d5db', borderRadius: 5, background: '#fff', cursor: 'pointer', fontSize: 12 }}>Dry run</button>
                          <button onClick={() => restore(job, false)} disabled={workingId === job.id} style={{ padding: '5px 9px', border: '1px solid #dc2626', borderRadius: 5, background: '#dc2626', color: '#fff', cursor: 'pointer', fontSize: 12 }}>Restore</button>
                        </div>
                      ) : (
                        <span style={{ color: '#94a3b8' }}>{job.result?.message ? String(job.result.message) : '-'}</span>
                      )}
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
