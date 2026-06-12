import { Fragment } from 'react';
import type { Folder } from '../types';

interface BreadcrumbProps {
  folderId: string;
  path: Folder[];
  onNavigate: (id: string | null) => void;
}

export default function Breadcrumb({ folderId: _folderId, path, onNavigate }: BreadcrumbProps) {
  return (
    <div style={{
      display: 'flex', alignItems: 'center', gap: 4, fontSize: 13,
      marginBottom: 12, color: '#64748b', flexShrink: 0,
    }}>
      <button
        onClick={() => onNavigate(null)}
        style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#2563eb', padding: 0, fontSize: 13 }}
      >
        Home
      </button>
      {path.map((folder, i) => (
        <Fragment key={folder.id}>
          <span style={{ color: '#cbd5e1' }}>/</span>
          {i === path.length - 1 ? (
            <span style={{ color: '#1e293b', fontWeight: 500 }}>{folder.name}</span>
          ) : (
            <button
              onClick={() => onNavigate(folder.id)}
              style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#2563eb', padding: 0, fontSize: 13 }}
            >
              {folder.name}
            </button>
          )}
        </Fragment>
      ))}
    </div>
  );
}