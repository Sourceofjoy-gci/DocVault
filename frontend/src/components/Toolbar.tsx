import { forwardRef } from 'react';
import type { SortKey } from './FileList';

export interface ToolbarProps {
  viewMode: 'list' | 'grid';
  onViewModeChange: (mode: 'list' | 'grid') => void;
  sort: SortKey;
  onSortChange: (sort: SortKey) => void;
  onNewFolder?: () => void;
  onUpload?: () => void;
  onCameraCapture?: () => void;
  onFolderUpload?: () => void;
  uploadDisabled?: boolean;
  selectedCount?: number;
  onBulkDelete?: () => void;
  onBulkDownload?: () => void;
  onBulkMove?: () => void;
  onClearSelection?: () => void;
}

const baseButton = {
  borderRadius: 6,
  padding: '6px 10px',
  cursor: 'pointer',
  fontSize: 12,
};

const Toolbar = forwardRef<HTMLInputElement, ToolbarProps>(({
  viewMode,
  onViewModeChange,
  sort,
  onSortChange,
  onNewFolder,
  onUpload,
  onCameraCapture,
  onFolderUpload,
  uploadDisabled = false,
  selectedCount = 0,
  onBulkDelete,
  onBulkDownload,
  onBulkMove,
  onClearSelection,
}, _ref) => {
  return (
    <div className="docuvault-toolbar">
      <button
        onClick={() => onViewModeChange(viewMode === 'list' ? 'grid' : 'list')}
        title="Toggle view"
        style={{ ...baseButton, background: '#f8fafc', border: '1px solid #d1d5db' }}
      >
        {viewMode === 'list' ? 'Grid' : 'List'}
      </button>

      <button
        onClick={onNewFolder}
        style={{ ...baseButton, background: '#fff', border: '1px solid #d1d5db', color: '#1e293b' }}
      >
        New folder
      </button>

      <button
        onClick={uploadDisabled ? undefined : onUpload}
        disabled={uploadDisabled}
        title={uploadDisabled ? 'Create a workspace before uploading files' : 'Upload files'}
        style={{
          ...baseButton,
          background: uploadDisabled ? '#93c5fd' : '#2563eb',
          border: 'none',
          cursor: uploadDisabled ? 'not-allowed' : 'pointer',
          color: '#fff',
        }}
      >
        Upload
      </button>

      <button
        className="mobile-only-inline"
        onClick={uploadDisabled ? undefined : onCameraCapture}
        disabled={uploadDisabled}
        title={uploadDisabled ? 'Create a workspace before capturing files' : 'Capture from camera'}
        style={{
          ...baseButton,
          background: uploadDisabled ? '#e2e8f0' : '#0f766e',
          border: 'none',
          cursor: uploadDisabled ? 'not-allowed' : 'pointer',
          color: uploadDisabled ? '#94a3b8' : '#fff',
        }}
      >
        Capture
      </button>

      <button
        onClick={uploadDisabled ? undefined : onFolderUpload}
        disabled={uploadDisabled}
        title={uploadDisabled ? 'Create a workspace before uploading folders' : 'Upload folder'}
        style={{
          ...baseButton,
          background: uploadDisabled ? '#e2e8f0' : '#fff',
          border: '1px solid #d1d5db',
          cursor: uploadDisabled ? 'not-allowed' : 'pointer',
          color: uploadDisabled ? '#94a3b8' : '#1e293b',
        }}
      >
        Folder upload
      </button>

      <div className="docuvault-toolbar-spacer" />

      <select
        value={sort}
        onChange={(e) => onSortChange(e.target.value as SortKey)}
        style={{ fontSize: 12, padding: '6px 8px', border: '1px solid #d1d5db', borderRadius: 6, color: '#1e293b' }}
      >
        <option value="name">Name</option>
        <option value="size">Size</option>
        <option value="modified">Modified</option>
      </select>

      {selectedCount > 0 && (
        <div className="docuvault-selection-actions">
          <span style={{ fontSize: 12, color: '#64748b' }}>
            {selectedCount} selected
          </span>
          <button onClick={onBulkDownload} style={{ fontSize: 12, padding: '4px 8px', border: '1px solid #d1d5db', borderRadius: 6, background: '#fff', cursor: 'pointer' }}>
            Download
          </button>
          <button onClick={onBulkMove} style={{ fontSize: 12, padding: '4px 8px', border: '1px solid #d1d5db', borderRadius: 6, background: '#fff', cursor: 'pointer' }}>
            Move
          </button>
          <button onClick={onBulkDelete} style={{ fontSize: 12, padding: '4px 8px', border: '1px solid #fca5a5', borderRadius: 6, background: '#fef2f2', color: '#dc2626', cursor: 'pointer' }}>
            Delete
          </button>
          <button onClick={onClearSelection} style={{ fontSize: 12, padding: '4px 8px', border: 'none', background: 'none', color: '#64748b', cursor: 'pointer' }}>
            Clear
          </button>
        </div>
      )}
    </div>
  );
});

Toolbar.displayName = 'Toolbar';
export default Toolbar;
