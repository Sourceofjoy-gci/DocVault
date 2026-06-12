import { useState, useCallback } from 'react';
import type { Folder, FileRecord } from '../types';
import ContextMenu, { ContextMenuItem } from './ContextMenu';

export type SortKey = 'name' | 'size' | 'modified';

interface FileListProps {
  folders: Folder[];
  files: FileRecord[];
  viewMode: 'list' | 'grid';
  selected: Set<string>;
  onSelect: (ids: Set<string>) => void;
  onFolderClick: (folder: Folder) => void;
  onFileClick: (file: FileRecord) => void;
  onToggleStar?: (file: FileRecord, e: React.MouseEvent) => void;
  onContextMenu: (e: React.MouseEvent, folder?: Folder, file?: FileRecord) => void;
  sortKey?: SortKey;
  onSortChange?: (key: SortKey) => void;
}

function formatSize(bytes: number) {
  if (!bytes || bytes < 1024) return bytes ? `${bytes} B` : '—';
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function SortIcon({ active, dir }: { active: boolean; dir: 'asc' | 'desc' }) {
  return (
    <span style={{ marginLeft: 4, fontSize: 10, color: active ? '#2563eb' : '#cbd5e1' }}>
      {active ? (dir === 'asc' ? '↑' : '↓') : '↕'}
    </span>
  );
}

export default function FileList({
  folders, files, viewMode, selected, onSelect,
  onFolderClick, onFileClick, onToggleStar, onContextMenu,
  sortKey = 'name', onSortChange,
}: FileListProps) {
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('asc');
  const [contextMenu, setContextMenu] = useState<{ x: number; y: number; items: ContextMenuItem[] } | null>(null);

  const handleSort = useCallback((key: SortKey) => {
    if (sortKey === key) {
      setSortDir(d => d === 'asc' ? 'desc' : 'asc');
    } else {
      setSortDir('asc');
      onSortChange?.(key);
    }
  }, [sortKey, onSortChange]);

  const toggle = (id: string, e: React.MouseEvent) => {
    e.stopPropagation();
    const next = new Set(selected);
    next.has(id) ? next.delete(id) : next.add(id);
    onSelect(next);
  };

  const handleRowContext = (e: React.MouseEvent, folder?: Folder, file?: FileRecord) => {
    e.preventDefault();
    e.stopPropagation();
    setContextMenu({ x: e.clientX, y: e.clientY, items: [] });
    onContextMenu(e, folder, file);
  };

  const openContextMenu = useCallback((cx: number, cy: number, citems: ContextMenuItem[]) => {
    setContextMenu({ x: cx, y: cy, items: citems });
  }, []);

  const closeContext = () => setContextMenu(null);

  // Expose for parent access
  (window as any).__openFileListContextMenu = openContextMenu;

  const sortedFolders = [...folders].sort((a, b) => {
    const cmp = a.name.localeCompare(b.name);
    return sortDir === 'asc' ? cmp : -cmp;
  });

  const sortedFiles = [...files].sort((a, b) => {
    let cmp = 0;
    if (sortKey === 'name') cmp = a.name.localeCompare(b.name);
    else if (sortKey === 'size') cmp = a.size_bytes - b.size_bytes;
    else if (sortKey === 'modified') cmp = new Date(a.updated_at).getTime() - new Date(b.updated_at).getTime();
    return sortDir === 'asc' ? cmp : -cmp;
  });

  const allItems = [
    ...sortedFolders.map(f => ({ type: 'folder' as const, item: f })),
    ...sortedFiles.map(f => ({ type: 'file' as const, item: f })),
  ];

  if (allItems.length === 0) {
    return (
      <div style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#94a3b8', fontSize: 14 }}>
        No files yet — drag something to upload or click New Folder
      </div>
    );
  }

  if (viewMode === 'grid') {
    return (
      <div className="docuvault-file-table-wrap">
        <div className="docuvault-file-grid">
          {allItems.map(({ type, item }) =>
            type === 'folder' ? (
              <div
                key={item.id}
                onClick={() => onFolderClick(item as Folder)}
                onContextMenu={(e) => handleRowContext(e, item as Folder)}
                style={{
                  cursor: 'pointer', textAlign: 'center', padding: 12, position: 'relative',
                  borderRadius: 8, border: selected.has(item.id) ? '2px solid #2563eb' : '1px solid #e5e7eb',
                  background: selected.has(item.id) ? '#eff6ff' : '#fff',
                  transition: 'border-color 0.1s, background 0.1s',
                }}
              >
                <div style={{ fontSize: 32 }}>📁</div>
                <div style={{ fontSize: 12, marginTop: 4, wordBreak: 'break-all' }}>{(item as Folder).name}</div>
              </div>
            ) : (
              <div
                key={item.id}
                onClick={() => onFileClick(item as FileRecord)}
                onContextMenu={(e) => handleRowContext(e, undefined, item as FileRecord)}
                style={{
                  cursor: 'pointer', textAlign: 'center', padding: 12,
                  borderRadius: 8, border: selected.has(item.id) ? '2px solid #2563eb' : '1px solid #e5e7eb',
                  background: selected.has(item.id) ? '#eff6ff' : '#fff',
                  transition: 'border-color 0.1s, background 0.1s',
                }}
              >
                {onToggleStar && (
                  <button
                    onClick={(e) => onToggleStar(item as FileRecord, e)}
                    aria-label={(item as FileRecord).is_starred ? 'Unstar file' : 'Star file'}
                    title={(item as FileRecord).is_starred ? 'Unstar' : 'Star'}
                    style={{
                      position: 'absolute', top: 6, right: 6, border: 'none',
                      background: 'transparent', color: (item as FileRecord).is_starred ? '#f59e0b' : '#94a3b8',
                      cursor: 'pointer', fontSize: 16, lineHeight: 1,
                    }}
                  >
                    {(item as FileRecord).is_starred ? '★' : '☆'}
                  </button>
                )}
                <div style={{ fontSize: 32 }}>📄</div>
                <div style={{ fontSize: 12, marginTop: 4, wordBreak: 'break-all' }}>{(item as FileRecord).name}</div>
                <div style={{ fontSize: 10, color: '#94a3b8' }}>{formatSize((item as FileRecord).size_bytes)}</div>
              </div>
            )
          )}
        </div>
        {contextMenu && contextMenu.items.length > 0 && (
          <ContextMenu x={contextMenu.x} y={contextMenu.y} items={contextMenu.items} onClose={closeContext} />
        )}
      </div>
    );
  }

  return (
    <div className="docuvault-file-table-wrap">
      <table className="docuvault-file-table">
        <thead>
          <tr style={{ borderBottom: '1px solid #e5e7eb' }}>
            <th style={{ padding: '8px 0', width: 32 }}></th>
            <th style={{ textAlign: 'left', padding: '8px 0', cursor: 'pointer', userSelect: 'none' }} onClick={() => handleSort('name')}>
              Name <SortIcon active={sortKey === 'name'} dir={sortDir} />
            </th>
            <th style={{ textAlign: 'right', padding: '8px 0', width: 100, cursor: 'pointer', userSelect: 'none' }} onClick={() => handleSort('size')}>
              Size <SortIcon active={sortKey === 'size'} dir={sortDir} />
            </th>
            <th style={{ textAlign: 'left', padding: '8px 0', width: 160, cursor: 'pointer', userSelect: 'none' }} onClick={() => handleSort('modified')}>
              Modified <SortIcon active={sortKey === 'modified'} dir={sortDir} />
            </th>
          </tr>
        </thead>
        <tbody>
          {allItems.map(({ type, item }) =>
            type === 'folder' ? (
              <tr
                key={item.id}
                onClick={() => onFolderClick(item as Folder)}
                onContextMenu={(e) => handleRowContext(e, item as Folder)}
                style={{ cursor: 'pointer', borderBottom: '1px solid #f1f5f9', background: selected.has(item.id) ? '#eff6ff' : 'transparent' }}
              >
                <td style={{ padding: '8px 0' }}>
                  <input type="checkbox" checked={selected.has(item.id)} onChange={(e) => toggle(item.id, e as unknown as React.MouseEvent)} onClick={(e) => e.stopPropagation()} />
                </td>
                <td style={{ padding: '8px 0' }}>📁 {(item as Folder).name}</td>
                <td style={{ textAlign: 'right', padding: '8px 0', color: '#94a3b8' }}>—</td>
                <td style={{ padding: '8px 0' }}>{new Date((item as Folder).updated_at).toLocaleDateString()}</td>
              </tr>
            ) : (
              <tr
                key={item.id}
                onClick={() => onFileClick(item as FileRecord)}
                onContextMenu={(e) => handleRowContext(e, undefined, item as FileRecord)}
                style={{ cursor: 'pointer', borderBottom: '1px solid #f1f5f9', background: selected.has(item.id) ? '#eff6ff' : 'transparent' }}
              >
                <td style={{ padding: '8px 0' }}>
                  <input type="checkbox" checked={selected.has(item.id)} onChange={(e) => toggle(item.id, e as unknown as React.MouseEvent)} onClick={(e) => e.stopPropagation()} />
                </td>
                <td style={{ padding: '8px 0' }}>
                  {onToggleStar && (
                    <button
                      onClick={(e) => onToggleStar(item as FileRecord, e)}
                      aria-label={(item as FileRecord).is_starred ? 'Unstar file' : 'Star file'}
                      title={(item as FileRecord).is_starred ? 'Unstar' : 'Star'}
                      style={{
                        border: 'none', background: 'transparent',
                        color: (item as FileRecord).is_starred ? '#f59e0b' : '#94a3b8',
                        cursor: 'pointer', fontSize: 16, lineHeight: 1, marginRight: 6,
                      }}
                    >
                      {(item as FileRecord).is_starred ? '★' : '☆'}
                    </button>
                  )}
                  📄 {(item as FileRecord).name}
                </td>
                <td style={{ textAlign: 'right', padding: '8px 0' }}>{formatSize((item as FileRecord).size_bytes)}</td>
                <td style={{ padding: '8px 0' }}>{new Date((item as FileRecord).updated_at).toLocaleDateString()}</td>
              </tr>
            )
          )}
        </tbody>
      </table>
      {contextMenu && contextMenu.items.length > 0 && (
        <ContextMenu x={contextMenu.x} y={contextMenu.y} items={contextMenu.items} onClose={closeContext} />
      )}
    </div>
  );
}
