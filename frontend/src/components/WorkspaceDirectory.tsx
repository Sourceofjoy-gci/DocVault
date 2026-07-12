import { useMemo, useState } from 'react';
import type { Folder, Workspace } from '../types';
import {
  formatBytes,
  formatWorkspaceCount,
  formatWorkspaceDate,
  isHiddenWorkspace,
  sortWorkspaces,
  workspaceCategory,
  workspaceCategoryLabel,
  workspaceFileCount,
  workspaceFolderCount,
  workspaceOwnerLabel,
  workspaceStatus,
} from '../utils/workspaces';

type WorkspaceFilter = 'active' | 'official' | 'operational' | 'personal' | 'hidden' | 'all';

interface WorkspaceDirectoryProps {
  workspaces: Workspace[];
  rootFolders: Folder[];
  isLoading?: boolean;
  onOpenWorkspace: (workspace: Workspace) => void;
  onOpenFolder: (folder: Folder) => void;
}

const filterLabels: Array<{ key: WorkspaceFilter; label: string }> = [
  { key: 'active', label: 'Active' },
  { key: 'official', label: 'Official' },
  { key: 'operational', label: 'Operational' },
  { key: 'personal', label: 'User' },
  { key: 'hidden', label: 'Dormant / system' },
  { key: 'all', label: 'All' },
];

function statusStyle(status: string) {
  if (status === 'Healthy') return { color: '#166534', background: '#dcfce7', border: '#bbf7d0' };
  if (status === 'Active') return { color: '#1d4ed8', background: '#dbeafe', border: '#bfdbfe' };
  if (status === 'Empty') return { color: '#92400e', background: '#fef3c7', border: '#fde68a' };
  if (status === 'System') return { color: '#6b21a8', background: '#f3e8ff', border: '#e9d5ff' };
  return { color: '#475569', background: '#f1f5f9', border: '#e2e8f0' };
}

export default function WorkspaceDirectory({
  workspaces,
  rootFolders,
  isLoading,
  onOpenWorkspace,
  onOpenFolder,
}: WorkspaceDirectoryProps) {
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState<WorkspaceFilter>('active');

  const rootFoldersByWorkspace = useMemo(() => {
    return rootFolders.reduce<Record<string, Folder[]>>((groups, folder) => {
      groups[folder.workspace_id] = groups[folder.workspace_id] || [];
      groups[folder.workspace_id].push(folder);
      return groups;
    }, {});
  }, [rootFolders]);

  const summary = useMemo(() => {
    const hidden = workspaces.filter(isHiddenWorkspace).length;
    const visible = workspaces.length - hidden;
    const files = workspaces.reduce((total, workspace) => total + workspaceFileCount(workspace), 0);
    const folders = workspaces.reduce((total, workspace) => total + workspaceFolderCount(workspace), 0);
    return { visible, hidden, files, folders };
  }, [workspaces]);

  const filtered = useMemo(() => {
    const normalizedQuery = query.trim().toLowerCase();
    return sortWorkspaces(workspaces).filter((workspace) => {
      const hidden = isHiddenWorkspace(workspace);
      const category = workspaceCategory(workspace);
      if (filter === 'active' && hidden) return false;
      if (filter === 'hidden' && !hidden) return false;
      if (filter !== 'active' && filter !== 'hidden' && filter !== 'all' && category !== filter) return false;
      if (!normalizedQuery) return true;
      const haystack = [
        workspace.name,
        workspace.type,
        workspaceOwnerLabel(workspace),
        workspaceCategoryLabel(category),
        workspaceStatus(workspace),
      ].join(' ').toLowerCase();
      return haystack.includes(normalizedQuery);
    });
  }, [filter, query, workspaces]);

  return (
    <section style={{ display: 'flex', flexDirection: 'column', gap: 16, minHeight: 0 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', gap: 16, alignItems: 'flex-start', flexWrap: 'wrap' }}>
        <div>
          <h1 style={{ margin: 0, fontSize: 22, lineHeight: 1.25 }}>Workspace Directory</h1>
          <p style={{ margin: '6px 0 0', color: '#64748b', maxWidth: 760, lineHeight: 1.45 }}>
            Manage the repository estate by purpose, owner, content volume, and activity. Empty and test workspaces are kept out of the default view.
          </p>
        </div>
        <div style={{ display: 'flex', gap: 12, color: '#475569', fontSize: 12, flexWrap: 'wrap' }}>
          <strong>{formatWorkspaceCount(summary.visible, 'active workspace')}</strong>
          <span>{formatWorkspaceCount(summary.hidden, 'hidden workspace')}</span>
          <span>{formatWorkspaceCount(summary.folders, 'folder')}</span>
          <span>{formatWorkspaceCount(summary.files, 'file')}</span>
        </div>
      </div>

      <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
        <input
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Search workspaces, owners, types..."
          aria-label="Search workspaces"
          style={{
            minWidth: 280,
            flex: '1 1 320px',
            padding: '9px 11px',
            border: '1px solid #cbd5e1',
            borderRadius: 6,
            fontSize: 13,
          }}
        />
        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }} aria-label="Workspace filters">
          {filterLabels.map((item) => (
            <button
              key={item.key}
              type="button"
              onClick={() => setFilter(item.key)}
              style={{
                border: `1px solid ${filter === item.key ? '#2563eb' : '#cbd5e1'}`,
                background: filter === item.key ? '#eff6ff' : '#fff',
                color: filter === item.key ? '#1d4ed8' : '#334155',
                borderRadius: 6,
                padding: '8px 10px',
                fontSize: 12,
                fontWeight: 600,
                cursor: 'pointer',
              }}
            >
              {item.label}
            </button>
          ))}
        </div>
      </div>

      <div style={{ border: '1px solid #e2e8f0', borderRadius: 8, overflow: 'hidden', background: '#fff', minHeight: 280 }}>
        <div style={{ overflow: 'auto' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', minWidth: 980, fontSize: 13 }}>
            <thead>
              <tr style={{ background: '#f8fafc', color: '#475569', textAlign: 'left' }}>
                <th style={{ padding: '11px 12px', borderBottom: '1px solid #e2e8f0' }}>Workspace</th>
                <th style={{ padding: '11px 12px', borderBottom: '1px solid #e2e8f0' }}>Type</th>
                <th style={{ padding: '11px 12px', borderBottom: '1px solid #e2e8f0' }}>Owner</th>
                <th style={{ padding: '11px 12px', borderBottom: '1px solid #e2e8f0' }}>Contents</th>
                <th style={{ padding: '11px 12px', borderBottom: '1px solid #e2e8f0' }}>Storage</th>
                <th style={{ padding: '11px 12px', borderBottom: '1px solid #e2e8f0' }}>Last activity</th>
                <th style={{ padding: '11px 12px', borderBottom: '1px solid #e2e8f0' }}>Status</th>
                <th style={{ padding: '11px 12px', borderBottom: '1px solid #e2e8f0' }} />
              </tr>
            </thead>
            <tbody>
              {isLoading && (
                <tr>
                  <td colSpan={8} style={{ padding: 28, color: '#64748b', textAlign: 'center' }}>
                    Loading workspace directory...
                  </td>
                </tr>
              )}
              {!isLoading && filtered.map((workspace) => {
                const category = workspaceCategory(workspace);
                const status = workspaceStatus(workspace);
                const badge = statusStyle(status);
                const roots = rootFoldersByWorkspace[workspace.id] || [];
                return (
                  <tr key={workspace.id} style={{ borderBottom: '1px solid #f1f5f9' }}>
                    <td style={{ padding: '12px', verticalAlign: 'top' }}>
                      <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
                        <button
                          type="button"
                          onClick={() => onOpenWorkspace(workspace)}
                          style={{
                            border: 0,
                            background: 'transparent',
                            padding: 0,
                            margin: 0,
                            textAlign: 'left',
                            cursor: 'pointer',
                            fontWeight: 700,
                            color: '#0f172a',
                            fontSize: 13,
                          }}
                        >
                          {workspace.name}
                        </button>
                        {roots.length > 0 ? (
                          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                            {roots.slice(0, 3).map((folder) => (
                              <button
                                key={folder.id}
                                type="button"
                                onClick={() => onOpenFolder(folder)}
                                style={{
                                  border: '1px solid #e2e8f0',
                                  background: '#f8fafc',
                                  borderRadius: 999,
                                  color: '#475569',
                                  cursor: 'pointer',
                                  fontSize: 11,
                                  padding: '3px 8px',
                                  maxWidth: 220,
                                  overflow: 'hidden',
                                  textOverflow: 'ellipsis',
                                  whiteSpace: 'nowrap',
                                }}
                              >
                                {folder.name}
                              </button>
                            ))}
                            {roots.length > 3 && <span style={{ color: '#94a3b8', fontSize: 11 }}>+{roots.length - 3} more</span>}
                          </div>
                        ) : (
                          <span style={{ color: '#94a3b8', fontSize: 12 }}>No root folders</span>
                        )}
                      </div>
                    </td>
                    <td style={{ padding: '12px', color: '#334155', verticalAlign: 'top' }}>
                      {workspaceCategoryLabel(category)}
                      <div style={{ color: '#94a3b8', fontSize: 11 }}>{workspace.type}</div>
                    </td>
                    <td style={{ padding: '12px', color: '#334155', verticalAlign: 'top' }}>{workspaceOwnerLabel(workspace)}</td>
                    <td style={{ padding: '12px', color: '#334155', verticalAlign: 'top' }}>
                      {formatWorkspaceCount(workspaceFolderCount(workspace), 'folder')}
                      <div style={{ color: '#64748b', fontSize: 12 }}>{formatWorkspaceCount(workspaceFileCount(workspace), 'file')}</div>
                    </td>
                    <td style={{ padding: '12px', color: '#334155', verticalAlign: 'top' }}>{formatBytes(workspace.storage_bytes)}</td>
                    <td style={{ padding: '12px', color: '#334155', verticalAlign: 'top' }}>{formatWorkspaceDate(workspace.last_activity_at || workspace.created_at)}</td>
                    <td style={{ padding: '12px', verticalAlign: 'top' }}>
                      <span style={{
                        display: 'inline-flex',
                        alignItems: 'center',
                        border: `1px solid ${badge.border}`,
                        background: badge.background,
                        color: badge.color,
                        borderRadius: 999,
                        padding: '3px 8px',
                        fontWeight: 700,
                        fontSize: 11,
                      }}>
                        {status}
                      </span>
                    </td>
                    <td style={{ padding: '12px', textAlign: 'right', verticalAlign: 'top' }}>
                      <button
                        type="button"
                        onClick={() => onOpenWorkspace(workspace)}
                        style={{
                          border: '1px solid #cbd5e1',
                          background: '#fff',
                          borderRadius: 6,
                          padding: '7px 10px',
                          color: '#1e293b',
                          cursor: 'pointer',
                          fontSize: 12,
                          fontWeight: 600,
                        }}
                      >
                        Open
                      </button>
                    </td>
                  </tr>
                );
              })}
              {!isLoading && filtered.length === 0 && (
                <tr>
                  <td colSpan={8} style={{ padding: 28, color: '#64748b', textAlign: 'center' }}>
                    No workspaces match this view.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
