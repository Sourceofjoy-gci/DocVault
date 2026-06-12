import { useEffect, useState } from 'react';
import { filesApi } from '../api/client';
import type { SharedFileRecord } from '../types';

export default function SharedWithMe() {
  const [files, setFiles] = useState<SharedFileRecord[]>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    setLoading(true);
    filesApi.sharedWithMe()
      .then((res) => setFiles(res.data.items || res.data || []))
      .catch(() => setFiles([]))
      .finally(() => setLoading(false));
  }, []);

  const formatSize = (bytes: number) => {
    if (!bytes) return 'Unknown';
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
  };

  return (
    <div>
      <h2 style={{ marginBottom: 16 }}>Shared with Me</h2>
      {loading ? (
        <p style={{ color: '#94a3b8' }}>Loading...</p>
      ) : files.length === 0 ? (
        <p style={{ color: '#94a3b8' }}>No files shared with you.</p>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
          {files.map((file) => (
            <div
              key={file.id}
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: 12,
                padding: '10px 12px',
                borderBottom: '1px solid #f1f5f9',
              }}
            >
              <span
                aria-hidden="true"
                style={{
                  width: 32,
                  height: 32,
                  borderRadius: 6,
                  background: '#eef2ff',
                  color: '#3730a3',
                  display: 'inline-flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  fontSize: 10,
                  fontWeight: 700,
                  letterSpacing: 0,
                }}
              >
                DOC
              </span>
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ fontSize: 13, fontWeight: 500, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {file.name}
                </div>
                <div style={{ fontSize: 11, color: '#94a3b8' }}>
                  {formatSize(file.size_bytes)}
                  {file.updated_at && ` - Modified ${new Date(file.updated_at).toLocaleDateString()}`}
                  {file.shared_at && ` - Shared ${new Date(file.shared_at).toLocaleDateString()}`}
                </div>
              </div>
              <span
                style={{
                  fontSize: 11,
                  color: '#475569',
                  background: '#f8fafc',
                  border: '1px solid #e2e8f0',
                  borderRadius: 6,
                  padding: '3px 8px',
                  textTransform: 'capitalize',
                  flexShrink: 0,
                }}
              >
                {file.permission_level}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
