import { useState, useEffect } from 'react';
import toast from 'react-hot-toast';
import { activityApi, filesApi } from '../api/client';
import type { ActivityItem, FileRecord, FileVersion } from '../types';
import { downloadBlob, openPdfInNewTab } from '../utils/fileActions';
import MetadataPanel from './MetadataPanel';
import TagEditor from './TagEditor';
import LegalHoldPanel from './LegalHoldPanel';
import CommentsPanel from './CommentsPanel';
import LifecyclePanel from './LifecyclePanel';
import DataProtectionPanel from './DataProtectionPanel';
import BarcodePanel from './BarcodePanel';
import OwnershipTransferDialog from './OwnershipTransferDialog';
import PdfPreviewActions, { isPdfMimeType } from './PdfPreviewActions';

interface PreviewPaneProps {
  file: FileRecord;
  onClose: () => void;
}

type Tab = 'details' | 'versions' | 'activity' | 'comments';

function formatSize(bytes: number) {
  if (!bytes) return 'Unknown';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function formatDate(iso: string | null) {
  if (!iso) return '-';
  return new Date(iso).toLocaleString();
}

function FileIcon({ mimeType }: { mimeType: string }) {
  if (mimeType?.startsWith('image/')) return '🖼';
  if (mimeType === 'application/pdf') return '📕';
  return '📄';
}

export default function PreviewPane({ file, onClose }: PreviewPaneProps) {
  const [activeTab, setActiveTab] = useState<Tab>('details');
  const [versions, setVersions] = useState<FileVersion[]>([]);
  const [loadingVersions, setLoadingVersions] = useState(false);
  const [previewSource, setPreviewSource] = useState<{ fileId: string; url: string } | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [activity, setActivity] = useState<ActivityItem[]>([]);
  const [loadingActivity, setLoadingActivity] = useState(false);
  const [transferOpen, setTransferOpen] = useState(false);

  const isImage = file.mime_type?.startsWith('image/');
  const isPdf = isPdfMimeType(file.mime_type);
  const canPreview = isImage || isPdf;
  const previewUrl = previewSource?.fileId === file.id ? previewSource.url : null;

  useEffect(() => {
    let previewObjectUrl: string | null = null;
    let cancelled = false;

    setPreviewSource(null);
    setPreviewError(null);
    if (!canPreview) {
      return () => {};
    }

    setPreviewLoading(true);
    filesApi.previewContent(file.id)
      .then((res) => {
        previewObjectUrl = URL.createObjectURL(res.data);
        if (cancelled) {
          URL.revokeObjectURL(previewObjectUrl);
          return;
        }
        setPreviewSource({ fileId: file.id, url: previewObjectUrl });
      })
      .catch(() => {
        if (!cancelled) setPreviewError('Preview not available');
      })
      .finally(() => {
        if (!cancelled) setPreviewLoading(false);
      });

    return () => {
      cancelled = true;
      if (previewObjectUrl) URL.revokeObjectURL(previewObjectUrl);
    };
  }, [canPreview, file.id]);

  const handleOpenPdf = (url: string) => {
    if (!openPdfInNewTab(url)) {
      toast.error('Could not open a new tab. Allow pop-ups for DocuVault and try again.');
    }
  };

  const handleDownloadPdf = async () => {
    try {
      const response = await filesApi.download(file.id);
      const blob = response.data instanceof Blob
        ? response.data
        : new Blob([response.data], { type: file.mime_type });
      downloadBlob(blob, file.name);
    } catch {
      toast.error('PDF could not be downloaded. Check your access and try again.');
    }
  };

  useEffect(() => {
    if (activeTab !== 'versions') return;
    setLoadingVersions(true);
    filesApi.versions(file.id)
      .then((res) => setVersions(res.data || []))
      .catch(() => setVersions([]))
      .finally(() => setLoadingVersions(false));
  }, [activeTab, file.id]);

  const loadActivity = async () => {
    setLoadingActivity(true);
    try {
      const res = await activityApi.file(file.id);
      setActivity(res.data || []);
    } catch {
      setActivity([]);
    } finally {
      setLoadingActivity(false);
    }
  };

  useEffect(() => {
    if (activeTab !== 'activity') return;
    void loadActivity();
  }, [activeTab, file.id]);

  const restoreVersion = async (versionId: string) => {
    const selected = versions.find((version) => version.id === versionId);
    const label = selected ? `version ${selected.version_number}` : 'this version';
    if (!window.confirm(`Restore ${label} as the current version?`)) return;
    await filesApi.restoreVersion(file.id, versionId);
    const res = await filesApi.versions(file.id);
    setVersions(res.data || []);
  };

  const renderPreview = () => {
    if (!canPreview) {
      return (
        <div style={{ padding: 32, textAlign: 'center', background: '#f8fafc', borderRadius: 8, margin: 16, color: '#94a3b8' }}>
          <div style={{ fontSize: 48, marginBottom: 8 }}><FileIcon mimeType={file.mime_type} /></div>
          <div style={{ fontSize: 13 }}>Preview not available for this file type</div>
          <div style={{ fontSize: 11, marginTop: 4 }}>{file.mime_type || 'Unknown type'}</div>
        </div>
      );
    }

    if (previewLoading) {
      return <div style={{ padding: 24, color: '#94a3b8' }}>Loading preview...</div>;
    }

    if (previewError || !previewUrl) {
      return <div style={{ padding: 24, color: '#b91c1c' }}>{previewError || 'Preview not available'}</div>;
    }

    if (isImage) {
      return (
        <div style={{ padding: 16, textAlign: 'center', background: '#f8fafc', borderRadius: 8, margin: 16 }}>
          <img
            src={previewUrl}
            alt={file.name}
            style={{ maxWidth: '100%', maxHeight: 280, borderRadius: 4, objectFit: 'contain' }}
          />
        </div>
      );
    }

    return (
      <div style={{ margin: 16, border: '1px solid #e5e7eb', borderRadius: 8, overflow: 'hidden', height: 320 }}>
        <iframe
          src={previewUrl}
          style={{ width: '100%', height: '100%', border: 'none' }}
          title={file.name}
        />
      </div>
    );
  };

  const tabs: { key: Tab; label: string }[] = [
    { key: 'details', label: 'Details' },
    { key: 'versions', label: 'Versions' },
    { key: 'activity', label: 'Activity' },
    { key: 'comments', label: 'Comments' },
  ];

  return (
    <div className="docuvault-preview-pane">
      <div style={{ display: 'flex', alignItems: 'center', padding: '12px 16px', borderBottom: '1px solid #f1f5f9' }}>
        <span style={{ fontSize: 20, marginRight: 8 }}><FileIcon mimeType={file.mime_type} /></span>
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ fontSize: 13, fontWeight: 600, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{file.name}</div>
        </div>
        <button
          onClick={onClose}
          style={{ background: 'none', border: 'none', cursor: 'pointer', fontSize: 18, color: '#94a3b8', padding: 4, lineHeight: 1 }}
          aria-label="Close preview"
        >
          x
        </button>
      </div>

      {isPdf && (
        <PdfPreviewActions
          previewUrl={previewLoading || previewError ? null : previewUrl}
          onOpen={handleOpenPdf}
          onDownload={handleDownloadPdf}
        />
      )}

      {renderPreview()}

      <div style={{ display: 'flex', borderBottom: '1px solid #e5e7eb', fontSize: 12 }}>
        {tabs.map(t => (
          <button
            key={t.key}
            onClick={() => setActiveTab(t.key)}
            style={{
              flex: 1, padding: '8px 0', background: 'none', border: 'none',
              cursor: 'pointer', fontSize: 12, fontWeight: activeTab === t.key ? 600 : 400,
              color: activeTab === t.key ? '#2563eb' : '#64748b',
              borderBottom: activeTab === t.key ? '2px solid #2563eb' : '2px solid transparent',
              marginBottom: -1,
            }}
          >
            {t.label}
          </button>
        ))}
      </div>

      <div style={{ flex: 1, overflow: 'auto', padding: 16, fontSize: 12 }}>
        {activeTab === 'details' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            {[
              ['Name', file.name],
              ['Type', file.mime_type || 'Unknown'],
              ['Size', formatSize(file.size_bytes)],
              ['Owner', file.uploaded_by],
              ['Created', formatDate(file.created_at)],
              ['Modified', formatDate(file.updated_at)],
              ['Version ID', file.current_version_id || '-'],
            ].map(([label, value]) => (
              <div key={label} style={{ display: 'flex', gap: 8 }}>
                <span style={{ color: '#94a3b8', minWidth: 70 }}>{label}</span>
                <span style={{ color: '#374151', wordBreak: 'break-all' }}>{value}</span>
              </div>
            ))}
            <button onClick={() => setTransferOpen(true)} style={{ alignSelf: 'flex-start', padding: '5px 10px', border: '1px solid #d1d5db', borderRadius: 5, background: 'none', cursor: 'pointer', fontSize: 12 }}>
              Transfer owner
            </button>
            <TagEditor file={file} />
            <MetadataPanel file={file} />
            <LegalHoldPanel file={file} />
            <LifecyclePanel file={file} />
            <BarcodePanel file={file} />
            <DataProtectionPanel file={file} />
          </div>
        )}

        {activeTab === 'versions' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            {loadingVersions ? (
              <p style={{ color: '#94a3b8' }}>Loading versions...</p>
            ) : versions.length === 0 ? (
              <p style={{ color: '#94a3b8' }}>No versions available.</p>
            ) : (
              versions.map((v) => (
                <div key={v.id} style={{ padding: '8px 0', borderBottom: '1px solid #f1f5f9', display: 'flex', alignItems: 'center', gap: 8 }}>
                  <div style={{ flex: 1 }}>
                    <div style={{ display: 'flex', gap: 6, alignItems: 'center', flexWrap: 'wrap' }}>
                      <span style={{ fontWeight: 500 }}>Version {v.version_number}</span>
                      {v.is_current && (
                        <span style={{ fontSize: 10, color: '#166534', background: '#dcfce7', padding: '2px 5px', borderRadius: 999 }}>
                          Current
                        </span>
                      )}
                    </div>
                    <div style={{ color: '#94a3b8', fontSize: 11 }}>
                      {formatSize(v.size_bytes)} - {formatDate(v.created_at)}
                      {v.created_by_email && <span style={{ marginLeft: 6 }}>- {v.created_by_display_name || v.created_by_email}</span>}
                      {v.change_note && <span style={{ marginLeft: 6 }}>- {v.change_note}</span>}
                    </div>
                    {v.restored_from_version_id && (
                      <div style={{ color: '#94a3b8', fontSize: 11, marginTop: 2 }}>
                        Restored from {v.restored_from_version_id.slice(0, 8)}
                      </div>
                    )}
                  </div>
                  <button
                    onClick={() => restoreVersion(v.id).catch(() => {})}
                    disabled={v.is_current}
                    style={{
                      padding: '3px 10px',
                      border: '1px solid #d1d5db',
                      borderRadius: 4,
                      background: v.is_current ? '#f8fafc' : 'none',
                      cursor: v.is_current ? 'default' : 'pointer',
                      fontSize: 11,
                      color: v.is_current ? '#94a3b8' : '#374151',
                    }}
                  >
                    Restore
                  </button>
                </div>
              ))
            )}
          </div>
        )}

        {activeTab === 'activity' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            {loadingActivity ? (
              <p style={{ color: '#94a3b8' }}>Loading activity...</p>
            ) : activity.length === 0 ? (
              <p style={{ color: '#94a3b8' }}>No activity yet.</p>
            ) : (
              activity.map((item) => (
                <div key={`${item.type}-${item.id}`} style={{ padding: '8px 0', borderBottom: '1px solid #f1f5f9' }}>
                  <div style={{ fontWeight: 500, color: '#111827' }}>
                    {item.type === 'comment' ? 'Comment' : item.message}
                  </div>
                  <div style={{ color: '#64748b', marginTop: 3, whiteSpace: 'pre-wrap', lineHeight: 1.4 }}>
                    {item.type === 'comment' ? item.message : item.type}
                  </div>
                  <div style={{ color: '#94a3b8', fontSize: 11, marginTop: 4 }}>{formatDate(item.created_at)}</div>
                </div>
              ))
            )}
          </div>
        )}

        {activeTab === 'comments' && (
          <CommentsPanel file={file} onCommentAdded={() => { void loadActivity(); }} />
        )}
      </div>
      <OwnershipTransferDialog
        open={transferOpen}
        resourceType="file"
        resourceId={file.id}
        onClose={() => setTransferOpen(false)}
      />
    </div>
  );
}
