import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { filesApi } from '../api/client';
import type { SharedItemRecord } from '../types';

export default function SharedWithMe() {
  const navigate = useNavigate();
  const [items, setItems] = useState<SharedItemRecord[]>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    setLoading(true);
    filesApi.sharedWithMe()
      .then((res) => setItems(res.data.items || res.data || []))
      .catch(() => setItems([]))
      .finally(() => setLoading(false));
  }, []);

  const formatSize = (bytes?: number | null) => {
    if (!bytes) return 'Unknown';
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
  };

  return (
    <div>
      <h2 style={{ marginBottom: 16 }}>Shared with Me</h2>
      {loading ? (
        <p style={{ color: '#94a3b8' }}>Loading...</p>
      ) : items.length === 0 ? (
        <p style={{ color: '#94a3b8' }}>No files or folders shared with you.</p>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
          {items.map((item) => {
            const isFolder = item.resource_type === 'folder';
            return (
              <div
                key={`${item.resource_type}-${item.id}`}
                onClick={() => {
                  if (isFolder) navigate(`/files/${item.id}`);
                }}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 12,
                  padding: '10px 12px',
                  borderBottom: '1px solid #f1f5f9',
                  cursor: isFolder ? 'pointer' : 'default',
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
                  {isFolder ? 'DIR' : 'DOC'}
                </span>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ fontSize: 13, fontWeight: 500, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {item.name}
                  </div>
                  <div style={{ fontSize: 11, color: '#94a3b8' }}>
                    {isFolder ? 'Folder' : formatSize(item.size_bytes)}
                    {item.updated_at && ` - Modified ${new Date(item.updated_at).toLocaleDateString()}`}
                    {item.shared_at && ` - Shared ${new Date(item.shared_at).toLocaleDateString()}`}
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
                  {item.permission_level}
                </span>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
