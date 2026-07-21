import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import type { Workspace, Folder } from '../types';
import { foldersApi } from '../api/client';
import {
  formatWorkspaceCount,
  isHiddenWorkspace,
  sortWorkspaces,
  workspaceCategory,
  workspaceCategoryLabel,
  workspaceFileCount,
  workspaceFolderCount,
  workspaceStatus,
} from '../utils/workspaces';

interface FolderTreeProps {
  workspaces: Workspace[];
  onFolderClick: (folder: Folder) => void;
  currentFolderId?: string | null;
  isAdminView?: boolean;
}

const primaryGroups = ['official', 'operational', 'personal'] as const;

function statusColor(status: string) {
  if (status === 'Healthy') return '#16a34a';
  if (status === 'Active') return '#2563eb';
  if (status === 'Empty') return '#d97706';
  if (status === 'System') return '#9333ea';
  return '#64748b';
}

function mapFolderItem(item: any): Folder {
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

export default function FolderTree({
  workspaces,
  onFolderClick,
  currentFolderId,
  isAdminView = false,
}: FolderTreeProps) {
  const navigate = useNavigate();
  const [expandedWs, setExpandedWs] = useState<Set<string>>(new Set());
  const [childFolders, setChildFolders] = useState<Record<string, Folder[]>>({});
  const [expandedFolders, setExpandedFolders] = useState<Set<string>>(new Set());
  const [wsRoots, setWsRoots] = useState<Record<string, Folder[]>>({});
  const [query, setQuery] = useState('');
  const [showHidden, setShowHidden] = useState(false);

  const orderedWorkspaces = useMemo(() => sortWorkspaces(workspaces), [workspaces]);
  const hiddenCount = useMemo(() => workspaces.filter(isHiddenWorkspace).length, [workspaces]);
  const normalizedQuery = query.trim().toLowerCase();

  const visibleAdminWorkspaces = useMemo(() => {
    return orderedWorkspaces.filter((workspace) => {
      if (!showHidden && isHiddenWorkspace(workspace)) return false;
      if (!normalizedQuery) return true;
      return [
        workspace.name,
        workspace.type,
        workspaceStatus(workspace),
        workspaceCategoryLabel(workspaceCategory(workspace)),
      ]
        .join(' ')
        .toLowerCase()
        .includes(normalizedQuery);
    });
  }, [normalizedQuery, orderedWorkspaces, showHidden]);

  const toggleWs = async (workspace: Workspace) => {
    const next = new Set(expandedWs);
    if (next.has(workspace.id)) {
      next.delete(workspace.id);
    } else {
      next.add(workspace.id);
      if (!wsRoots[workspace.id]) {
        try {
          const response = await foldersApi.roots(workspace.id);
          const roots = (response.data.items as any[])
            .filter((item: any) => item.type === 'folder')
            .map(mapFolderItem);
          setWsRoots((previous) => ({ ...previous, [workspace.id]: roots }));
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
          const response = await foldersApi.contents(folder.id);
          const children = (response.data.items as any[])
            .filter((item: any) => item.type === 'folder')
            .map(mapFolderItem);
          setChildFolders((previous) => ({ ...previous, [folder.id]: children }));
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
            type="button"
            onClick={() => toggleFolder(folder)}
            style={{
              background: 'none',
              border: 'none',
              cursor: 'pointer',
              color: '#94a3b8',
              padding: '2px 4px',
              fontSize: 10,
            }}
          >
            {isExpanded ? 'v' : '>'}
          </button>
          <span
            onClick={() => onFolderClick(folder)}
            style={{
              cursor: 'pointer',
              fontSize: 12,
              padding: '3px 5px',
              borderRadius: 4,
              background: isActive ? '#3b82f6' : 'transparent',
              color: isActive ? '#fff' : '#334155',
              overflow: 'hidden',
              textOverflow: 'ellipsis',
              whiteSpace: 'nowrap',
            }}
          >
            {folder.name}
          </span>
        </div>
        {isExpanded && children.map((child) => renderFolder(child, depth + 1))}
      </div>
    );
  };

  const renderWorkspace = (workspace: Workspace, compact = false) => {
    const isExpanded = expandedWs.has(workspace.id);
    const roots = wsRoots[workspace.id] || [];
    const status = workspaceStatus(workspace);

    return (
      <div key={workspace.id} style={{ marginBottom: compact ? 4 : 6 }}>
        <button
          type="button"
          onClick={() => toggleWs(workspace)}
          style={{
            background: compact ? 'transparent' : '#f8fafc',
            border: compact ? 'none' : '1px solid #e2e8f0',
            borderRadius: compact ? 0 : 6,
            cursor: 'pointer',
            color: '#0f172a',
            padding: compact ? '4px 0' : '8px',
            display: 'grid',
            gridTemplateColumns: '12px minmax(0, 1fr)',
            gap: 6,
            width: '100%',
            textAlign: 'left',
          }}
        >
          <span style={{ fontSize: 10, color: '#94a3b8', paddingTop: 2 }}>
            {isExpanded ? 'v' : '>'}
          </span>
          <span style={{ minWidth: 0 }}>
            <span style={{
              display: 'block',
              fontWeight: 650,
              fontSize: 12,
              overflow: 'hidden',
              textOverflow: 'ellipsis',
              whiteSpace: 'nowrap',
            }}>
              {workspace.name}
            </span>
            {!compact && (
              <span style={{ display: 'flex', gap: 6, alignItems: 'center', color: '#64748b', fontSize: 11, marginTop: 3, flexWrap: 'wrap' }}>
                <span>{formatWorkspaceCount(workspaceFolderCount(workspace), 'folder')}</span>
                <span>{formatWorkspaceCount(workspaceFileCount(workspace), 'file')}</span>
                <span style={{ color: statusColor(status), fontWeight: 700 }}>{status}</span>
              </span>
            )}
          </span>
        </button>
        {isExpanded && (
          <div style={{ paddingLeft: 14, paddingTop: 5 }}>
            {roots.map((root) => renderFolder(root, 1))}
            {roots.length === 0 && (
              <div style={{ paddingLeft: 18, fontSize: 11, color: '#64748b', fontStyle: 'italic' }}>
                No active root folders
              </div>
            )}
          </div>
        )}
      </div>
    );
  };

  if (isAdminView) {
    const grouped = primaryGroups.map((category) => ({
      category,
      label: workspaceCategoryLabel(category),
      items: visibleAdminWorkspaces.filter((workspace) => workspaceCategory(workspace) === category),
    }));
    const hiddenItems = visibleAdminWorkspaces.filter((workspace) => {
      const category = workspaceCategory(workspace);
      return category === 'dormant' || category === 'system';
    });

    return (
      <div style={{ fontSize: 13 }}>
        <div style={{
          fontWeight: 700,
          marginBottom: 8,
          color: '#64748b',
          textTransform: 'uppercase',
          fontSize: 11,
          letterSpacing: '0.05em',
        }}>
          Repository
        </div>

        <input
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Find workspace"
          aria-label="Find workspace"
          style={{
            width: '100%',
            boxSizing: 'border-box',
            border: '1px solid #cbd5e1',
            background: '#fff',
            color: '#0f172a',
            borderRadius: 6,
            padding: '8px 9px',
            fontSize: 12,
            marginBottom: 10,
          }}
        />

        <button
          type="button"
          onClick={() => navigate('/files')}
          style={{
            background: !currentFolderId ? '#2563eb' : '#fff',
            border: !currentFolderId ? '1px solid #2563eb' : '1px solid #e2e8f0',
            borderRadius: 6,
            cursor: 'pointer',
            color: !currentFolderId ? '#fff' : '#0f172a',
            padding: '8px 9px',
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'flex-start',
            gap: 2,
            width: '100%',
            fontWeight: 700,
            fontSize: 12,
            marginBottom: 12,
          }}
        >
          Workspace Directory
          <span style={{ color: !currentFolderId ? '#dbeafe' : '#64748b', fontSize: 11, fontWeight: 500 }}>
            {workspaces.length - hiddenCount} active, {hiddenCount} hidden
          </span>
        </button>

        {grouped.map((group) => group.items.length > 0 && (
          <section key={group.category} style={{ marginBottom: 14 }}>
            <div style={{
              color: '#64748b',
              fontSize: 10,
              fontWeight: 800,
              letterSpacing: '0.05em',
              textTransform: 'uppercase',
              marginBottom: 6,
            }}>
              {group.label}
            </div>
            {group.items.map((workspace) => renderWorkspace(workspace))}
          </section>
        ))}

        <section style={{ marginTop: 8 }}>
          <button
            type="button"
            onClick={() => setShowHidden((value) => !value)}
            style={{
              width: '100%',
              border: '1px solid #e2e8f0',
              background: '#f8fafc',
              color: '#334155',
              borderRadius: 6,
              padding: '8px',
              cursor: 'pointer',
              fontSize: 12,
              fontWeight: 700,
              textAlign: 'left',
            }}
          >
            {showHidden ? 'Hide dormant & system' : `Dormant & system (${hiddenCount})`}
          </button>
          {showHidden && hiddenItems.length > 0 && (
            <div style={{ marginTop: 8 }}>
              {hiddenItems.map((workspace) => renderWorkspace(workspace, true))}
            </div>
          )}
        </section>
      </div>
    );
  }

  return (
    <div style={{ fontSize: 13 }}>
      <div style={{
        fontWeight: 600,
        marginBottom: 8,
        color: '#64748b',
        textTransform: 'uppercase',
        fontSize: 11,
        letterSpacing: '0.05em',
      }}>
        Workspaces
      </div>

      <button
        type="button"
        onClick={() => navigate('/files')}
        style={{
          background: 'none',
          border: 'none',
          cursor: 'pointer',
          color: !currentFolderId ? '#2563eb' : '#334155',
          padding: '4px 0',
          display: 'flex',
          alignItems: 'center',
          gap: 6,
          width: '100%',
          fontWeight: !currentFolderId ? 600 : 400,
          fontSize: 13,
          marginBottom: 4,
        }}
      >
        My Files
      </button>

      {orderedWorkspaces.map((workspace) => renderWorkspace(workspace, true))}
    </div>
  );
}
