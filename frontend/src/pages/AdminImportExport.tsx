import { useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { importExportApi, workspacesApi } from '../api/client';
import type { ImportExportJob, Workspace } from '../types';

export default function AdminImportExport() {
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [workspaceId, setWorkspaceId] = useState('');
  const [sourceUri, setSourceUri] = useState('s3://legacy-bucket/batch');
  const [jobs, setJobs] = useState<ImportExportJob[]>([]);

  useEffect(() => {
    workspacesApi.list()
      .then((response) => {
        const items = response.data.items || response.data || [];
        setWorkspaces(items);
        if (items.length > 0) setWorkspaceId(items[0].id);
      })
      .catch(() => setWorkspaces([]));
  }, []);

  const addJob = (job: ImportExportJob) => {
    setJobs((current) => [job, ...current.filter((item) => item.id !== job.id)]);
  };

  const createImport = async () => {
    if (!workspaceId || !sourceUri.trim()) return;
    try {
      const response = await importExportApi.createImport({ workspace_id: workspaceId, source_uri: sourceUri.trim() });
      addJob(response.data);
      toast.success('Import job queued');
    } catch {
      toast.error('Import job could not be queued');
    }
  };

  const createExport = async () => {
    if (!workspaceId) return;
    try {
      const response = await importExportApi.createExport({ workspace_id: workspaceId, format: 'manifest-json' });
      addJob(response.data);
      toast.success('Export generated');
    } catch {
      toast.error('Export job could not be created');
    }
  };

  const refreshJob = async (job: ImportExportJob) => {
    try {
      const response = job.job_type === 'import'
        ? await importExportApi.getImport(job.id)
        : await importExportApi.getExport(job.id);
      addJob(response.data);
    } catch {
      toast.error('Job status could not be refreshed');
    }
  };

  const download = async (job: ImportExportJob) => {
    try {
      const response = await importExportApi.downloadExport(job.id);
      const url = URL.createObjectURL(response.data);
      const link = document.createElement('a');
      link.href = url;
      link.download = `export-${job.id}.json`;
      link.click();
      URL.revokeObjectURL(url);
    } catch {
      toast.error('Export could not be downloaded');
    }
  };

  return (
    <div>
      <div style={{ marginBottom: 16 }}>
        <h1 style={{ margin: 0, fontSize: 24 }}>Import / Export</h1>
        <p style={{ margin: '4px 0 0', color: '#64748b', fontSize: 13 }}>Bulk import queueing and export manifest generation.</p>
      </div>

      <section style={{ border: '1px solid #e5e7eb', borderRadius: 8, background: '#fff', padding: 14, marginBottom: 16 }}>
        <div style={{ display: 'grid', gridTemplateColumns: '220px minmax(0, 1fr) 110px 110px', gap: 8, alignItems: 'center' }}>
          <select value={workspaceId} onChange={(event) => setWorkspaceId(event.target.value)} style={{ padding: '8px 10px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 13 }}>
            <option value="">Choose workspace</option>
            {workspaces.map((workspace) => (
              <option key={workspace.id} value={workspace.id}>{workspace.name}</option>
            ))}
          </select>
          <input value={sourceUri} onChange={(event) => setSourceUri(event.target.value)} placeholder="source URI" style={{ padding: '8px 10px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 13 }} />
          <button onClick={createImport} style={{ padding: '8px 12px', border: 'none', borderRadius: 6, background: '#2563eb', color: '#fff', cursor: 'pointer', fontSize: 13 }}>
            Import
          </button>
          <button onClick={createExport} style={{ padding: '8px 12px', border: '1px solid #d1d5db', borderRadius: 6, background: '#fff', cursor: 'pointer', fontSize: 13 }}>
            Export
          </button>
        </div>
      </section>

      <section style={{ border: '1px solid #e5e7eb', borderRadius: 8, background: '#fff', overflow: 'hidden' }}>
        {jobs.length === 0 ? (
          <p style={{ padding: 14, color: '#94a3b8' }}>No import or export jobs started in this session.</p>
        ) : (
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
            <thead>
              <tr style={{ textAlign: 'left', color: '#64748b', borderBottom: '1px solid #f1f5f9' }}>
                <th style={{ padding: 12 }}>Type</th>
                <th style={{ padding: 12 }}>Status</th>
                <th style={{ padding: 12 }}>Parameters</th>
                <th style={{ padding: 12, width: 170 }}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {jobs.map((job) => (
                <tr key={job.id} style={{ borderBottom: '1px solid #f8fafc' }}>
                  <td style={{ padding: 12 }}>{job.job_type}</td>
                  <td style={{ padding: 12 }}>{job.status}</td>
                  <td style={{ padding: 12, wordBreak: 'break-word' }}>{JSON.stringify(job.parameters)}</td>
                  <td style={{ padding: 12 }}>
                    <div style={{ display: 'flex', gap: 6 }}>
                      <button onClick={() => refreshJob(job)} style={{ padding: '5px 9px', border: '1px solid #d1d5db', borderRadius: 5, background: '#fff', cursor: 'pointer', fontSize: 12 }}>Refresh</button>
                      {job.job_type === 'export' && (
                        <button onClick={() => download(job)} style={{ padding: '5px 9px', border: '1px solid #2563eb', borderRadius: 5, background: '#2563eb', color: '#fff', cursor: 'pointer', fontSize: 12 }}>Download</button>
                      )}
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
