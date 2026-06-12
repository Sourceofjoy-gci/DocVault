import { useQuery } from '@tanstack/react-query';
import { indexingApi } from '../api/client';
import type { IndexingJob } from '../types';

export default function AdminIndexing() {
  const { data: jobs = [], isLoading, refetch } = useQuery({
    queryKey: ['indexing-jobs'],
    queryFn: async (): Promise<IndexingJob[]> => {
      const res = await indexingApi.jobs();
      return res.data;
    },
  });

  const statusColor = (status: IndexingJob['status']) => {
    if (status === 'completed') return '#166534';
    if (status === 'failed') return '#b91c1c';
    if (status === 'running') return '#1d4ed8';
    return '#92400e';
  };

  return (
    <div style={{ display: 'grid', gap: 16 }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
        <div>
          <h2 style={{ margin: 0, fontSize: 20, color: '#0f172a' }}>Indexing</h2>
          <p style={{ margin: '4px 0 0', color: '#64748b', fontSize: 13 }}>OCR and search indexing jobs</p>
        </div>
        <button
          onClick={() => refetch()}
          style={{ border: '1px solid #d1d5db', borderRadius: 6, background: '#fff', padding: '8px 12px', cursor: 'pointer', fontSize: 13 }}
        >
          Refresh
        </button>
      </div>

      {isLoading ? (
        <div style={{ color: '#64748b' }}>Loading...</div>
      ) : jobs.length === 0 ? (
        <div style={{ border: '1px solid #e5e7eb', borderRadius: 8, padding: 18, color: '#64748b', background: '#fff' }}>
          No indexing jobs
        </div>
      ) : (
        <div style={{ border: '1px solid #e5e7eb', borderRadius: 8, overflow: 'hidden', background: '#fff' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
            <thead style={{ background: '#f8fafc', color: '#475569' }}>
              <tr>
                <th style={{ textAlign: 'left', padding: 10 }}>Job</th>
                <th style={{ textAlign: 'left', padding: 10 }}>File</th>
                <th style={{ textAlign: 'left', padding: 10 }}>Status</th>
                <th style={{ textAlign: 'left', padding: 10 }}>Updated</th>
                <th style={{ textAlign: 'left', padding: 10 }}>Error</th>
              </tr>
            </thead>
            <tbody>
              {jobs.map((job) => (
                <tr key={job.id} style={{ borderTop: '1px solid #f1f5f9' }}>
                  <td style={{ padding: 10 }}>{job.job_type}</td>
                  <td style={{ padding: 10, color: '#64748b' }}>{job.file_id.slice(0, 8)}</td>
                  <td style={{ padding: 10, color: statusColor(job.status), fontWeight: 600 }}>{job.status}</td>
                  <td style={{ padding: 10, color: '#64748b' }}>{new Date(job.updated_at).toLocaleString()}</td>
                  <td style={{ padding: 10, color: '#b91c1c' }}>{job.error_message || ''}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
