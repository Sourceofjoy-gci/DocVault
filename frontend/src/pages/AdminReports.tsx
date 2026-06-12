import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { reportsApi } from '../api/client';

type ReportsState = Record<string, unknown>;

const reportCalls = [
  ['Usage', 'usage'],
  ['Sharing', 'sharing'],
  ['Audit', 'audit'],
  ['Retention', 'retention'],
  ['Search', 'search'],
  ['Storage', 'storage'],
  ['User Activity', 'userActivity'],
] as const;

function renderValue(value: unknown): string {
  if (value == null) return '-';
  if (typeof value === 'object') return JSON.stringify(value, null, 2);
  return String(value);
}

export default function AdminReports() {
  const [reports, setReports] = useState<ReportsState>({});
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const responses = await Promise.all(reportCalls.map(([, key]) => reportsApi[key]()));
      const nextReports: ReportsState = {};
      responses.forEach((response, index) => {
        nextReports[reportCalls[index][0]] = response.data;
      });
      setReports(nextReports);
    } catch {
      setReports({});
      toast.error('Reports could not be loaded');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const downloadUsage = async () => {
    try {
      const response = await reportsApi.exportCsv('usage');
      const url = URL.createObjectURL(response.data);
      const link = document.createElement('a');
      link.href = url;
      link.download = 'usage-report.csv';
      link.click();
      URL.revokeObjectURL(url);
    } catch {
      toast.error('Usage report could not be exported');
    }
  };

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, marginBottom: 16 }}>
        <div>
          <h1 style={{ margin: 0, fontSize: 24 }}>Reports</h1>
          <p style={{ margin: '4px 0 0', color: '#64748b', fontSize: 13 }}>Usage, sharing, audit, retention, search, storage, and user activity reports.</p>
        </div>
        <div style={{ display: 'flex', gap: 8 }}>
          <button onClick={load} disabled={loading} style={{ padding: '8px 12px', border: '1px solid #d1d5db', borderRadius: 6, background: '#fff', cursor: 'pointer', fontSize: 13 }}>
            Refresh
          </button>
          <button onClick={downloadUsage} style={{ padding: '8px 12px', border: 'none', borderRadius: 6, background: '#2563eb', color: '#fff', cursor: 'pointer', fontSize: 13 }}>
            Export Usage CSV
          </button>
        </div>
      </div>

      {loading ? (
        <p style={{ color: '#94a3b8' }}>Loading reports...</p>
      ) : (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: 10 }}>
          {Object.entries(reports).map(([title, data]) => (
            <section key={title} style={{ border: '1px solid #e5e7eb', borderRadius: 8, background: '#fff', padding: 14, minHeight: 160 }}>
              <h2 style={{ margin: '0 0 10px', fontSize: 16 }}>{title}</h2>
              {data && typeof data === 'object' && !Array.isArray(data) ? (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                  {Object.entries(data as Record<string, unknown>).map(([key, value]) => (
                    <div key={key}>
                      <div style={{ color: '#64748b', fontSize: 11, textTransform: 'uppercase' }}>{key.replace(/_/g, ' ')}</div>
                      <pre style={{ margin: '3px 0 0', whiteSpace: 'pre-wrap', wordBreak: 'break-word', fontFamily: 'inherit', fontSize: 12, color: '#111827' }}>{renderValue(value)}</pre>
                    </div>
                  ))}
                </div>
              ) : (
                <pre style={{ margin: 0, whiteSpace: 'pre-wrap', fontFamily: 'inherit', fontSize: 12 }}>{renderValue(data)}</pre>
              )}
            </section>
          ))}
        </div>
      )}
    </div>
  );
}
