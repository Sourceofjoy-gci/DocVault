import { useState, useEffect, useCallback } from 'react';
import { filesApi } from '../api/client';
import type { FileRecord } from '../types';

export default function Starred() {
  const [files, setFiles] = useState<FileRecord[]>([]);
  const [loading, setLoading] = useState(false);

  const loadStarred = useCallback(async () => {
    setLoading(true);
    try {
      const res = await filesApi.starred();
      const items = res.data.items || res.data || [];
      setFiles(items.map((file: FileRecord) => ({ ...file, is_starred: true })));
    } catch {
      setFiles([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { loadStarred(); }, [loadStarred]);

  const unstar = async (file: FileRecord, e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      await filesApi.unstar(file.id);
      loadStarred();
    } catch {}
  };

  const formatSize = (bytes: number) => {
    if (!bytes) return 'Unknown';
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
  };

  return (
    <div>
      <h2 style={{ marginBottom: 16 }}>Starred</h2>
      {loading ? (
        <p style={{ color: '#94a3b8' }}>Loading...</p>
      ) : files.length === 0 ? (
        <p style={{ color: '#94a3b8' }}>No starred files.</p>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
          {files.map((file) => (
            <div
              key={file.id}
              style={{ display: 'flex', alignItems: 'center', gap: 12, padding: '10px 12px', borderBottom: '1px solid #f1f5f9' }}
            >
              <button
                onClick={(e) => unstar(file, e)}
                style={{ fontSize: 18, cursor: 'pointer', color: '#f59e0b', border: 'none', background: 'transparent', lineHeight: 1 }}
                title="Unstar"
                aria-label="Unstar file"
              >
                ★
              </button>
              <div style={{ flex: 1 }}>
                <div style={{ fontSize: 13, fontWeight: 500 }}>{file.name}</div>
                <div style={{ fontSize: 11, color: '#94a3b8' }}>
                  {formatSize(file.size_bytes)}
                  {file.updated_at && ` - Modified ${new Date(file.updated_at).toLocaleDateString()}`}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
