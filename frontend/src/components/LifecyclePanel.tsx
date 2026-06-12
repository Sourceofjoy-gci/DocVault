import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { lifecycleApi } from '../api/client';
import type { FileRecord, LifecycleInfo } from '../types';

interface LifecyclePanelProps {
  file: FileRecord;
}

const STATES = [
  'uploaded',
  'scanning',
  'quarantined',
  'stored',
  'ocr_pending',
  'indexed',
  'active',
  'locked',
  'archived',
  'on_legal_hold',
  'in_trash',
  'disposed',
];

function labelState(state: string) {
  return state.replace(/_/g, ' ');
}

export default function LifecyclePanel({ file }: LifecyclePanelProps) {
  const [info, setInfo] = useState<LifecycleInfo | null>(null);
  const [stateDraft, setStateDraft] = useState('active');
  const [countDraft, setCountDraft] = useState('');
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const response = await lifecycleApi.get(file.id);
      const nextInfo: LifecycleInfo = response.data;
      setInfo(nextInfo);
      setStateDraft(nextInfo.lifecycle_state);
      setCountDraft(nextInfo.version_retention_count == null ? '' : String(nextInfo.version_retention_count));
    } catch {
      setInfo(null);
    } finally {
      setLoading(false);
    }
  }, [file.id]);

  useEffect(() => {
    load();
  }, [load]);

  const saveState = async () => {
    setSaving(true);
    try {
      await lifecycleApi.updateState(file.id, stateDraft);
      toast.success('Lifecycle state updated');
      await load();
    } catch {
      toast.error('Lifecycle state could not be updated');
    } finally {
      setSaving(false);
    }
  };

  const saveRetention = async () => {
    const value = countDraft.trim() ? Number(countDraft) : null;
    setSaving(true);
    try {
      await lifecycleApi.updateRetention(file.id, { version_retention_count: value });
      toast.success('Retention policy updated');
      await load();
    } catch {
      toast.error('Retention policy could not be updated');
    } finally {
      setSaving(false);
    }
  };

  const pruneVersions = async () => {
    if (!window.confirm('Prune versions outside the retention limit?')) return;
    setSaving(true);
    try {
      const response = await lifecycleApi.pruneVersions(file.id);
      toast.success(`Pruned ${response.data.pruned_count} versions`);
      await load();
    } catch {
      toast.error('Versions could not be pruned');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div style={{ borderTop: '1px solid #f1f5f9', paddingTop: 12 }}>
      <div style={{ fontSize: 13, fontWeight: 600, marginBottom: 8 }}>Lifecycle</div>
      {loading ? (
        <p style={{ color: '#94a3b8' }}>Loading lifecycle...</p>
      ) : !info ? (
        <p style={{ color: '#94a3b8' }}>Lifecycle is not available.</p>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          <div>
            <label style={{ display: 'block', color: '#64748b', fontSize: 11, marginBottom: 4 }}>State</label>
            <div style={{ display: 'flex', gap: 6 }}>
              <select
                value={stateDraft}
                onChange={(event) => setStateDraft(event.target.value)}
                style={{ flex: 1, minWidth: 0, padding: '6px 8px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 12 }}
              >
                {STATES.map((state) => (
                  <option key={state} value={state}>{labelState(state)}</option>
                ))}
              </select>
              <button onClick={saveState} disabled={saving || stateDraft === info.lifecycle_state} style={{ padding: '6px 10px', border: '1px solid #d1d5db', borderRadius: 6, background: 'none', cursor: 'pointer', fontSize: 12 }}>
                Save
              </button>
            </div>
          </div>

          <div>
            <label style={{ display: 'block', color: '#64748b', fontSize: 11, marginBottom: 4 }}>Retained versions</label>
            <div style={{ display: 'flex', gap: 6 }}>
              <input
                type="number"
                min={1}
                value={countDraft}
                onChange={(event) => setCountDraft(event.target.value)}
                placeholder="No limit"
                style={{ flex: 1, minWidth: 0, padding: '6px 8px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 12 }}
              />
              <button onClick={saveRetention} disabled={saving} style={{ padding: '6px 10px', border: '1px solid #d1d5db', borderRadius: 6, background: 'none', cursor: 'pointer', fontSize: 12 }}>
                Save
              </button>
              <button onClick={pruneVersions} disabled={saving || !info.version_retention_count} style={{ padding: '6px 10px', border: '1px solid #d1d5db', borderRadius: 6, background: 'none', cursor: 'pointer', fontSize: 12 }}>
                Prune
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
