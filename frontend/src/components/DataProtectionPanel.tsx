import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { dataProtectionApi } from '../api/client';
import type { DataProtectionPolicy, FileRecord } from '../types';

interface DataProtectionPanelProps {
  file: FileRecord;
}

export default function DataProtectionPanel({ file }: DataProtectionPanelProps) {
  const [policy, setPolicy] = useState<DataProtectionPolicy | null>(null);
  const [downloadsDisabled, setDownloadsDisabled] = useState(false);
  const [previewsDisabled, setPreviewsDisabled] = useState(false);
  const [reason, setReason] = useState('');
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const response = await dataProtectionApi.getFilePolicy(file.id);
      const nextPolicy: DataProtectionPolicy | null = response.data;
      setPolicy(nextPolicy);
      setDownloadsDisabled(Boolean(nextPolicy?.downloads_disabled));
      setPreviewsDisabled(Boolean(nextPolicy?.previews_disabled));
      setReason(nextPolicy?.reason || '');
    } catch {
      setPolicy(null);
    } finally {
      setLoading(false);
    }
  }, [file.id]);

  useEffect(() => {
    load();
  }, [load]);

  const save = async () => {
    try {
      await dataProtectionApi.upsertFilePolicy(file.id, {
        downloads_disabled: downloadsDisabled,
        previews_disabled: previewsDisabled,
        reason: reason.trim() || null,
      });
      toast.success('Protection policy saved');
      await load();
    } catch {
      toast.error('Protection policy could not be saved');
    }
  };

  return (
    <div style={{ borderTop: '1px solid #f1f5f9', paddingTop: 12 }}>
      <div style={{ fontSize: 13, fontWeight: 600, marginBottom: 8 }}>Data protection</div>
      {loading ? (
        <p style={{ color: '#94a3b8' }}>Loading policy...</p>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
          <label style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
            <input type="checkbox" checked={downloadsDisabled} onChange={(event) => setDownloadsDisabled(event.target.checked)} />
            <span>Block downloads</span>
          </label>
          <label style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
            <input type="checkbox" checked={previewsDisabled} onChange={(event) => setPreviewsDisabled(event.target.checked)} />
            <span>Block previews</span>
          </label>
          <input
            value={reason}
            onChange={(event) => setReason(event.target.value)}
            placeholder="Reason"
            style={{ padding: '6px 8px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 12 }}
          />
          <button onClick={save} style={{ alignSelf: 'flex-start', padding: '5px 10px', border: '1px solid #2563eb', borderRadius: 5, background: '#2563eb', color: '#fff', cursor: 'pointer', fontSize: 12 }}>
            Save policy
          </button>
          {policy && <div style={{ color: '#94a3b8', fontSize: 11 }}>Updated {new Date(policy.updated_at).toLocaleString()}</div>}
        </div>
      )}
    </div>
  );
}
