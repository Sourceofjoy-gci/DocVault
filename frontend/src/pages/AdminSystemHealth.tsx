import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { systemApi } from '../api/client';
import type { SystemHealth } from '../types';

function badge(status: string) {
  if (status === 'ok' || status === 'healthy') return { background: '#dcfce7', color: '#166534' };
  if (status === 'degraded') return { background: '#fef3c7', color: '#92400e' };
  return { background: '#fee2e2', color: '#b91c1c' };
}

export default function AdminSystemHealth() {
  const [health, setHealth] = useState<SystemHealth | null>(null);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const response = await systemApi.health();
      setHealth(response.data);
    } catch {
      setHealth(null);
      toast.error('System health could not be loaded');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const overall = badge(health?.status || 'error');

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, marginBottom: 16 }}>
        <div>
          <h1 style={{ margin: 0, fontSize: 24 }}>System Health</h1>
          <p style={{ margin: '4px 0 0', color: '#64748b', fontSize: 13 }}>Service readiness, worker dependencies, and migration visibility.</p>
        </div>
        <button onClick={load} disabled={loading} style={{ padding: '8px 12px', border: '1px solid #d1d5db', borderRadius: 6, background: '#fff', cursor: 'pointer', fontSize: 13 }}>
          Refresh
        </button>
      </div>

      <section style={{ border: '1px solid #e5e7eb', borderRadius: 8, padding: 14, background: '#fff', marginBottom: 16 }}>
        <div style={{ color: '#64748b', fontSize: 12 }}>Overall status</div>
        <span style={{ ...overall, display: 'inline-block', marginTop: 6, padding: '4px 9px', borderRadius: 999, fontSize: 13, fontWeight: 700 }}>
          {loading ? 'loading' : health?.status || 'unavailable'}
        </span>
      </section>

      {!health ? (
        <p style={{ color: '#94a3b8' }}>{loading ? 'Loading system health...' : 'System health is unavailable.'}</p>
      ) : (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: 10 }}>
          {Object.entries(health.checks).map(([name, check]) => {
            const styles = badge(check.status);
            return (
              <section key={name} style={{ border: '1px solid #e5e7eb', borderRadius: 8, background: '#fff', padding: 14 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8, alignItems: 'center', marginBottom: 8 }}>
                  <h2 style={{ margin: 0, fontSize: 16, textTransform: 'capitalize' }}>{name}</h2>
                  <span style={{ ...styles, padding: '3px 8px', borderRadius: 999, fontSize: 12, fontWeight: 700 }}>{check.status}</span>
                </div>
                <div style={{ color: '#334155', fontSize: 13, lineHeight: 1.45 }}>{check.message}</div>
                {Object.keys(check.details || {}).length > 0 && (
                  <pre style={{ margin: '10px 0 0', whiteSpace: 'pre-wrap', wordBreak: 'break-word', color: '#64748b', fontFamily: 'inherit', fontSize: 12 }}>
                    {JSON.stringify(check.details, null, 2)}
                  </pre>
                )}
              </section>
            );
          })}
        </div>
      )}
    </div>
  );
}
