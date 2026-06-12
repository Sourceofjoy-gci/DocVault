import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { governanceApi } from '../api/client';
import type { FileRecord, LegalHold } from '../types';

interface LegalHoldPanelProps {
  file: FileRecord;
}

export default function LegalHoldPanel({ file }: LegalHoldPanelProps) {
  const [holds, setHolds] = useState<LegalHold[]>([]);
  const [reason, setReason] = useState('');
  const [loading, setLoading] = useState(false);

  const loadHolds = useCallback(async () => {
    setLoading(true);
    try {
      const res = await governanceApi.fileLegalHolds(file.id);
      setHolds(res.data || []);
    } catch {
      setHolds([]);
    } finally {
      setLoading(false);
    }
  }, [file.id]);

  useEffect(() => {
    loadHolds();
  }, [loadHolds]);

  const placeHold = async () => {
    const trimmed = reason.trim();
    if (!trimmed) return;
    try {
      await governanceApi.placeLegalHold(file.id, trimmed);
      toast.success('Legal hold placed');
      setReason('');
      await loadHolds();
    } catch {
      toast.error('Legal hold could not be placed');
    }
  };

  const releaseHold = async (hold: LegalHold) => {
    try {
      await governanceApi.releaseLegalHold(hold.id);
      toast.success('Legal hold released');
      await loadHolds();
    } catch {
      toast.error('Legal hold could not be released');
    }
  };

  return (
    <div style={{ borderTop: '1px solid #f1f5f9', paddingTop: 12 }}>
      <div style={{ fontSize: 13, fontWeight: 600, marginBottom: 8 }}>Legal holds</div>
      {loading ? (
        <p style={{ color: '#94a3b8' }}>Loading legal holds...</p>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
          {holds.length === 0 && <p style={{ color: '#94a3b8', margin: 0 }}>No legal holds.</p>}
          {holds.map((hold) => (
            <div key={hold.id} style={{ border: '1px solid #e5e7eb', borderRadius: 6, padding: 8 }}>
              <div style={{ fontSize: 12, fontWeight: 600 }}>{hold.reason}</div>
              <div style={{ fontSize: 11, color: '#64748b', marginTop: 2 }}>
                {hold.released_at ? `Released ${new Date(hold.released_at).toLocaleDateString()}` : `Placed ${new Date(hold.placed_at).toLocaleDateString()}`}
              </div>
              {!hold.released_at && (
                <button onClick={() => releaseHold(hold)} style={{ marginTop: 6, padding: '4px 8px', border: '1px solid #d1d5db', borderRadius: 5, background: 'none', cursor: 'pointer', fontSize: 11 }}>
                  Release
                </button>
              )}
            </div>
          ))}
          <div style={{ display: 'flex', gap: 6 }}>
            <input
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              placeholder="Reason"
              style={{ flex: 1, minWidth: 0, padding: '6px 8px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 12 }}
            />
            <button onClick={placeHold} style={{ padding: '6px 10px', border: 'none', borderRadius: 6, background: '#2563eb', color: '#fff', cursor: 'pointer', fontSize: 12 }}>
              Place
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
