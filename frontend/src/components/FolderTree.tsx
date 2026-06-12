import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import type { Workspace, Folder } from '../types';
import { foldersApi } from '../api/client';

interface FolderTreeProps {
  workspaces: Workspace[];
  onFolderClick: (folder: Folder) => void;
  currentFolderId?: string | null;
}

export default function FolderTree({ workspaces, onFolderClick, currentFolderId }: FolderTreeProps) {
  const navigate = useNavigate();
  const [expandedWs, setExpandedWs] = useState<Set<string>>(new Set());
  const [childFolders, setChildFolders] = useState<Record<string, Folder[]>>({});
  const [expandedFolders, setExpandedFolders] = useState<Set<string>>(new Set());
  const [wsRoots, setWsRoots] = useState<Record<string, Folder[]>>({});

  const toggleWs = async (ws: Workspace) => {
    const next = new Set(expandedWs);
    if (next.has(ws.id)) {
      next.delete(ws.id);
    } else {
      next.add(ws.id);
      if (!wsRoots[ws.id]) {
        try {
          const res = await foldersApi.roots(ws.id);
          const roots: Folder[] = (res.data.items as any[])
            .filter((item: any) => item.type === 'folder')
            .map((item: any): Folder => ({
              id: item.id,
              name: item.name,
              parent_id: item.parent_id,
              workspace_id: item.workspace_id,
              created_by_id: item.created_by_id,
              created_at: item.created_at,
              updated_at: item.updated_at,
              is_deleted: item.is_deleted,
              deleted_at: item.deleted_at,
            }));
          setWsRoots(prev => ({ ...prev, [ws.id]: roots }));
        } catch {}
      }
    }
    setExpandedWs(next);
  };

  const toggleFolder = async (folder: Folder) => {
    const next = new Set(expandedFolders);
    if (next.has(folder.id)) {
      next.delete(folder.id);
    } else {
      next.add(folder.id);
      if (!childFolders[folder.id]) {
        try {
          const res = await foldersApi.contents(folder.id);
          const children: Folder[] = (res.data.items as any[])
            .filter((item: any) => item.type === 'folder')
            .map((item: any): Folder => ({
              id: item.id,
              name: item.name,
              parent_id: item.parent_id,
              workspace_id: item.workspace_id,
              created_by_id: item.created_by_id,
              created_at: item.created_at,
              updated_at: item.updated_at,
              is_deleted: item.is_deleted,
              deleted_at: item.deleted_at,
            }));
          setChildFolders(prev => ({ ...prev, [folder.id]: children }));
        } catch {}
      }
    }
    setExpandedFolders(next);
  };

  const renderFolder = (folder: Folder, depth: number): React.ReactNode => {
    const children = childFolders[folder.id] || [];
    const isExpanded = expandedFolders.has(folder.id);
    const isActive = currentFolderId === folder.id;

    return (
      <div key={folder.id}>
        <div style={{ display: 'flex', alignItems: 'center', paddingLeft: depth * 12 }}>
          <button
            onClick={() => toggleFolder(folder)}
            style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#94a3b8', padding: '2px 4px', fontSize: 10 }}
          >
            {isExpanded ? '▼' : '▶'}
          </button>
          <span
            onClick={() => onFolderClick(folder)}
            style={{
              cursor: 'pointer',
              fontSize: 13,
              padding: '2px 4px',
              borderRadius: 4,
              background: isActive ? '#3b82f6' : 'transparent',
              color: isActive ? '#fff' : '#e2e8f0',
            }}
          >
            📁 {folder.name}
          </span>
        </div>
        {isExpanded && children.map(child => renderFolder(child, depth + 1))}
      </div>
    );
  };

  return (
    <div style={{ fontSize: 13 }}>
      <div style={{
        fontWeight: 600, marginBottom: 8, color: '#94a3b8',
        textTransform: 'uppercase', fontSize: 11, letterSpacing: '0.05em',
      }}>
        Workspaces
      </div>

      <button
        onClick={() => navigate('/files')}
        style={{
          background: 'none', border: 'none', cursor: 'pointer',
          color: !currentFolderId ? '#60a5fa' : '#e2e8f0',
          padding: '4px 0', display: 'flex', alignItems: 'center', gap: 6,
          width: '100%', fontWeight: !currentFolderId ? 600 : 400,
          fontSize: 13, marginBottom: 4,
        }}
      >
        🏠 My Files
      </button>

      {workspaces.map((ws) => {
        const isExpanded = expandedWs.has(ws.id);
        const roots = wsRoots[ws.id] || [];
        return (
          <div key={ws.id} style={{ marginBottom: 2 }}>
            <button
              onClick={() => toggleWs(ws)}
              style={{
                background: 'none', border: 'none', cursor: 'pointer',
                color: '#e2e8f0', padding: '4px 0', display: 'flex',
                alignItems: 'center', gap: 4, width: '100%', fontWeight: 500, fontSize: 13,
              }}
            >
              <span style={{ fontSize: 10, color: '#94a3b8', width: 12 }}>
                {isExpanded ? '▼' : '▶'}
              </span>
              📁 {ws.name}
            </button>
            {isExpanded && (
              <div style={{ paddingLeft: 12 }}>
                {roots.map(root => renderFolder(root, 1))}
                {roots.length === 0 && (
                  <div style={{ paddingLeft: 20, fontSize: 11, color: '#64748b', fontStyle: 'italic' }}>
                    No folders yet
                  </div>
                )}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
