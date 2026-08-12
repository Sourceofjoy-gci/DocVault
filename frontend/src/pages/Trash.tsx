import { useState, useCallback, useEffect } from 'react';
import toast from 'react-hot-toast';
import { filesApi, foldersApi } from '../api/client';
import { useAuth } from '../context/AuthContext';
import type { FileRecord, Folder } from '../types';

type TrashFile = FileRecord & { type: 'file' };
type TrashFolder = Folder & { type: 'folder' };
type TrashItem = TrashFile | TrashFolder;

const normalizeArray = <T,>(value: unknown): T[] => {
  if (Array.isArray(value)) return value as T[];
  if (value && typeof value === 'object' && Array.isArray((value as { items?: unknown }).items)) {
    return (value as { items: T[] }).items;
  }
  return [];
};

export default function Trash() {
  const { user } = useAuth();
  const [items, setItems] = useState<TrashItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [actioning, setActioning] = useState(false);
  const effectiveRoleSlugs = new Set(user?.role_slugs || []);
  const canPermanentlyDelete = user?.role === 'admin'
    || effectiveRoleSlugs.has('system_administrator');

  const loadTrashed = useCallback(async () => {
    setLoading(true);
    try {
      const [filesResult, foldersResult] = await Promise.allSettled([
        filesApi.trash(),
        foldersApi.trash(),
      ]);

      const fileItems: TrashFile[] =
        filesResult.status === 'fulfilled'
          ? normalizeArray<FileRecord>(filesResult.value.data).map((file) => ({ ...file, type: 'file' }))
          : [];
      const folderItems: TrashFolder[] =
        foldersResult.status === 'fulfilled'
          ? normalizeArray<Folder>(foldersResult.value.data).map((folder) => ({ ...folder, type: 'folder' }))
          : [];

      if (filesResult.status === 'rejected' || foldersResult.status === 'rejected') {
        toast.error('Some trash items could not be loaded');
      }

      setItems(
        [...folderItems, ...fileItems].sort((a, b) => {
          const aDate = a.deleted_at ? new Date(a.deleted_at).getTime() : 0;
          const bDate = b.deleted_at ? new Date(b.deleted_at).getTime() : 0;
          return bDate - aDate;
        })
      );
    } catch {
      setItems([]);
      toast.error('Trash could not be loaded');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadTrashed();
  }, [loadTrashed]);

  const restoreItem = async (item: TrashItem) => {
    if (item.type === 'file') {
      await filesApi.restore(item.id);
    } else {
      await foldersApi.restore(item.id);
    }
  };

  const permanentlyDeleteItem = async (item: TrashItem) => {
    if (item.type === 'file') {
      await filesApi.permanentDelete(item.id);
    } else {
      await foldersApi.permanentDelete(item.id);
    }
  };

  const handleRestore = async (item: TrashItem) => {
    setActioning(true);
    try {
      await restoreItem(item);
      toast.success(`${item.name} restored`);
      await loadTrashed();
    } catch {
      toast.error(`Could not restore ${item.name}`);
    } finally {
      setActioning(false);
    }
  };

  const handleRestoreAll = async () => {
    setActioning(true);
    try {
      const results = await Promise.allSettled(items.map(restoreItem));
      const failed = results.filter((result) => result.status === 'rejected').length;
      if (failed) {
        toast.error(`${failed} item${failed === 1 ? '' : 's'} could not be restored`);
      } else {
        toast.success('Trash restored');
      }
      await loadTrashed();
    } finally {
      setActioning(false);
    }
  };

  const handleEmptyTrash = async () => {
    if (!window.confirm('Permanently delete all items in trash? This cannot be undone.')) return;

    setActioning(true);
    try {
      const results = await Promise.allSettled(items.map(permanentlyDeleteItem));
      const failed = results.filter((result) => result.status === 'rejected').length;
      if (failed) {
        toast.error(`${failed} item${failed === 1 ? '' : 's'} could not be permanently deleted`);
      } else {
        toast.success('Trash emptied');
      }
      await loadTrashed();
    } finally {
      setActioning(false);
    }
  };

  const formatSize = (bytes: number) => {
    if (!bytes) return 'Unknown size';
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
  };

  const describeItem = (item: TrashItem) => {
    const deleted = item.deleted_at ? `Deleted ${new Date(item.deleted_at).toLocaleDateString()}` : 'Deleted';
    if (item.type === 'folder') return `Folder - ${deleted}`;
    return `${formatSize(item.size_bytes)} - ${deleted}`;
  };

  return (
    <div>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 16, gap: 12 }}>
        <h2 style={{ margin: 0 }}>Trash</h2>
        {items.length > 0 && (
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <button
              onClick={handleRestoreAll}
              disabled={actioning}
              style={{ padding: '6px 14px', border: '1px solid #d1d5db', borderRadius: 4, background: 'none', cursor: actioning ? 'default' : 'pointer', fontSize: 12 }}
            >
              Restore All
            </button>
            {canPermanentlyDelete && (
              <button
                onClick={handleEmptyTrash}
                disabled={actioning}
                style={{ padding: '6px 14px', border: '1px solid #ef4444', borderRadius: 4, background: 'none', color: '#ef4444', cursor: actioning ? 'default' : 'pointer', fontSize: 12 }}
              >
                Empty Trash
              </button>
            )}
          </div>
        )}
      </div>
      {loading ? (
        <p style={{ color: '#94a3b8' }}>Loading...</p>
      ) : items.length === 0 ? (
        <p style={{ color: '#94a3b8' }}>Trash is empty.</p>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
          {items.map((item) => (
            <div key={`${item.type}-${item.id}`} style={{ display: 'flex', alignItems: 'center', gap: 12, padding: '10px 12px', borderBottom: '1px solid #f1f5f9' }}>
              <span
                aria-hidden="true"
                style={{ width: 56, fontSize: 10, fontWeight: 700, color: item.type === 'folder' ? '#0f766e' : '#2563eb', textTransform: 'uppercase' }}
              >
                {item.type}
              </span>
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ fontSize: 13, fontWeight: 500, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{item.name}</div>
                <div style={{ fontSize: 11, color: '#94a3b8' }}>{describeItem(item)}</div>
              </div>
              <button
                onClick={() => handleRestore(item)}
                disabled={actioning}
                style={{ padding: '4px 12px', border: '1px solid #d1d5db', borderRadius: 4, background: 'none', cursor: actioning ? 'default' : 'pointer', fontSize: 12 }}
              >
                Restore
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
