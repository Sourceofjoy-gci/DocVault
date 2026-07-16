import { useEffect, useState } from 'react';
import { foldersApi } from '../api/client';
import type { Folder, Workspace } from '../types';

export interface MoveTarget {
  id: string;
  name: string;
  type: 'file' | 'folder';
  workspace_id?: string;
}

interface FolderOption {
  folder: Folder;
  depth: number;
}

interface MoveDialogProps {
  isOpen: boolean;
  target: MoveTarget | null;
  workspaces: Workspace[];
  onClose: () => void;
  onMove: (destinationFolderId: string | null) => Promise<void>;
}

function mapFolder(item: any): Folder {
  return {
    id: item.id,
    name: item.name,
    parent_id: item.parent_id,
    workspace_id: item.workspace_id,
    created_by_id: item.created_by_id,
    created_at: item.created_at,
    updated_at: item.updated_at,
    is_deleted: item.is_deleted,
    deleted_at: item.deleted_at,
  };
}

export default function MoveDialog({ isOpen, target, workspaces, onClose, onMove }: MoveDialogProps) {
  const [folders, setFolders] = useState<FolderOption[]>([]);
  const [selectedFolderId, setSelectedFolderId] = useState<string | null | undefined>(undefined);
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!isOpen) return;
    setSelectedFolderId(undefined);
    setFolders([]);
    setLoading(true);

    const load = async () => {
      const options: FolderOption[] = [];

      async function loadChildren(parent: Folder, depth: number) {
        options.push({ folder: parent, depth });
        const res = await foldersApi.contents(parent.id);
        const children = (res.data.items as any[])
          .filter((item: any) => item.type === 'folder')
          .map(mapFolder);
        for (const child of children) {
          await loadChildren(child, depth + 1);
        }
      }

      for (const workspace of workspaces) {
        const rootRes = await foldersApi.roots(workspace.id);
        const roots = (rootRes.data.items as any[])
          .filter((item: any) => item.type === 'folder')
          .map(mapFolder);
        for (const root of roots) {
          await loadChildren(root, 0);
        }
      }

      setFolders(options);
    };

    load()
      .catch(() => setFolders([]))
      .finally(() => setLoading(false));
  }, [isOpen, workspaces]);

  if (!isOpen || !target) return null;

  const canMoveToRoot = target.type === 'folder';
  const availableFolders = folders.filter(({ folder }) => {
    if (target.type === 'folder') {
      return folder.id !== target.id && folder.workspace_id === target.workspace_id;
    }
    return true;
  });
  const canSubmit = selectedFolderId !== undefined && (target.type === 'folder' || selectedFolderId !== null);

  const submit = async () => {
    if (!canSubmit) return;
    setSubmitting(true);
    try {
      await onMove(selectedFolderId ?? null);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      style={{
        position: 'fixed', inset: 0, background: 'rgba(15, 23, 42, 0.45)', zIndex: 120,
        display: 'flex', alignItems: 'center', justifyContent: 'center',
      }}
      onClick={(e) => e.target === e.currentTarget && onClose()}
      onKeyDown={(e) => e.key === 'Escape' && onClose()}
    >
      <div role="dialog" aria-modal="true" aria-labelledby="move-dialog-title" style={{ width: 420, maxHeight: '72vh', background: '#fff', borderRadius: 8, boxShadow: '0 18px 48px rgba(15,23,42,0.2)', display: 'flex', flexDirection: 'column' }}>
        <div style={{ padding: '16px 18px', borderBottom: '1px solid #e5e7eb' }}>
          <h2 id="move-dialog-title" style={{ fontSize: 16, fontWeight: 650, margin: 0 }}>Move {target.type}</h2>
          <div style={{ fontSize: 12, color: '#64748b', marginTop: 3, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
            {target.name}
          </div>
        </div>

        <div style={{ padding: 12, overflow: 'auto' }}>
          {loading ? (
            <div style={{ color: '#94a3b8', padding: 16 }}>Loading folders...</div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
              {canMoveToRoot && (
                <label style={{ display: 'flex', gap: 8, alignItems: 'center', padding: '8px 10px', borderRadius: 6, cursor: 'pointer', background: selectedFolderId === null ? '#eff6ff' : 'transparent' }}>
                  <input
                    type="radio"
                    name="destination"
                    checked={selectedFolderId === null}
                    onChange={() => setSelectedFolderId(null)}
                  />
                  <span style={{ fontSize: 13 }}>Workspace root</span>
                </label>
              )}

              {availableFolders.map(({ folder, depth }) => (
                <label
                  key={folder.id}
                  style={{
                    display: 'flex', gap: 8, alignItems: 'center', padding: '8px 10px',
                    paddingLeft: 10 + depth * 18, borderRadius: 6, cursor: 'pointer',
                    background: selectedFolderId === folder.id ? '#eff6ff' : 'transparent',
                  }}
                >
                  <input
                    type="radio"
                    name="destination"
                    checked={selectedFolderId === folder.id}
                    onChange={() => setSelectedFolderId(folder.id)}
                  />
                  <span style={{ fontSize: 13 }}>📁 {folder.name}</span>
                </label>
              ))}

              {availableFolders.length === 0 && !canMoveToRoot && (
                <div style={{ color: '#94a3b8', padding: 16 }}>No destination folders available.</div>
              )}
            </div>
          )}
        </div>

        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, padding: 14, borderTop: '1px solid #e5e7eb' }}>
          <button
            onClick={onClose}
            style={{ padding: '8px 14px', border: '1px solid #d1d5db', borderRadius: 6, background: '#fff', cursor: 'pointer', fontSize: 13 }}
          >
            Cancel
          </button>
          <button
            onClick={submit}
            disabled={!canSubmit || submitting}
            style={{
              padding: '8px 14px', border: 'none', borderRadius: 6,
              background: !canSubmit || submitting ? '#cbd5e1' : '#2563eb',
              color: '#fff', cursor: !canSubmit || submitting ? 'not-allowed' : 'pointer', fontSize: 13,
            }}
          >
            {submitting ? 'Moving...' : 'Move'}
          </button>
        </div>
      </div>
    </div>
  );
}
