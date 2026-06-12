import { useState } from 'react';
import toast from 'react-hot-toast';
import { dataProtectionApi } from '../api/client';

export default function AdminDataProtection() {
  const [fileId, setFileId] = useState('');
  const [downloadsDisabled, setDownloadsDisabled] = useState(false);
  const [previewsDisabled, setPreviewsDisabled] = useState(false);
  const [reason, setReason] = useState('');

  const load = async () => {
    if (!fileId.trim()) return;
    try {
      const response = await dataProtectionApi.getFilePolicy(fileId.trim());
      const policy = response.data;
      setDownloadsDisabled(Boolean(policy?.downloads_disabled));
      setPreviewsDisabled(Boolean(policy?.previews_disabled));
      setReason(policy?.reason || '');
    } catch {
      toast.error('Policy could not be loaded');
    }
  };

  const save = async () => {
    if (!fileId.trim()) return;
    try {
      await dataProtectionApi.upsertFilePolicy(fileId.trim(), {
        downloads_disabled: downloadsDisabled,
        previews_disabled: previewsDisabled,
        reason: reason.trim() || null,
      });
      toast.success('Policy saved');
    } catch {
      toast.error('Policy could not be saved');
    }
  };

  return (
    <div>
      <h1 style={{ fontSize: 24, marginBottom: 16 }}>Data Protection</h1>
      <section style={{ border: '1px solid #e5e7eb', borderRadius: 8, background: '#fff', padding: 16, maxWidth: 760 }}>
        <div style={{ display: 'flex', gap: 8, marginBottom: 16 }}>
          <input
            value={fileId}
            onChange={(event) => setFileId(event.target.value)}
            placeholder="File ID"
            style={{ flex: 1, padding: '8px 10px', border: '1px solid #d1d5db', borderRadius: 6 }}
          />
          <button onClick={load} style={{ padding: '8px 12px', border: '1px solid #d1d5db', borderRadius: 6, background: 'none', cursor: 'pointer' }}>
            Load
          </button>
        </div>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          <label style={{ display: 'flex', gap: 8 }}>
            <input type="checkbox" checked={downloadsDisabled} onChange={(event) => setDownloadsDisabled(event.target.checked)} />
            <span>Block downloads</span>
          </label>
          <label style={{ display: 'flex', gap: 8 }}>
            <input type="checkbox" checked={previewsDisabled} onChange={(event) => setPreviewsDisabled(event.target.checked)} />
            <span>Block previews</span>
          </label>
          <input value={reason} onChange={(event) => setReason(event.target.value)} placeholder="Reason" style={{ padding: '8px 10px', border: '1px solid #d1d5db', borderRadius: 6 }} />
          <button onClick={save} style={{ alignSelf: 'flex-start', padding: '8px 12px', border: '1px solid #2563eb', borderRadius: 6, background: '#2563eb', color: '#fff', cursor: 'pointer' }}>
            Save policy
          </button>
        </div>
      </section>
    </div>
  );
}
