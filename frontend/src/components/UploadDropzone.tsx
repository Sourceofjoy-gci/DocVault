import { useState, useRef, useCallback } from 'react';
import type { UploadProgress } from '../hooks/useFiles';

interface UploadDropzoneProps {
  onDrop: (files: File[], onProgress: (p: UploadProgress) => void) => void;
  children: React.ReactNode;
  uploadProgress?: UploadProgress[];
  onRetry?: (id: string) => void;
}

export default function UploadDropzone({ onDrop, children, uploadProgress = [], onRetry }: UploadDropzoneProps) {
  const [dragging, setDragging] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    setDragging(false);
    const files = Array.from(e.dataTransfer.files);
    if (files.length > 0) {
      onDrop(files, () => {}); // parent handles progress via callback
    }
  }, [onDrop]);

  const handleFileInput = useCallback((e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files || []);
    if (files.length > 0) {
      onDrop(files, () => {});
    }
    e.target.value = '';
  }, [onDrop]);

  return (
    <div className="docuvault-dropzone">
      <div
        onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
        onDragLeave={(e) => { if (e.currentTarget.contains(e.relatedTarget as Node)) return; setDragging(false); }}
        onDrop={handleDrop}
        style={{ flex: 1, position: 'relative', overflow: 'hidden' }}
      >
        {dragging && (
          <div style={{
            position: 'absolute', inset: 0, background: 'rgba(37,99,235,0.08)',
            border: '2px dashed #2563eb', borderRadius: 8, zIndex: 10,
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            color: '#2563eb', fontSize: 16, fontWeight: 600, pointerEvents: 'none',
          }}>
            Drop files to upload
          </div>
        )}
        {children}
      </div>

      {uploadProgress.length > 0 && (
        <div style={{
          borderTop: '1px solid #e5e7eb',
          padding: '8px 12px',
          background: '#f8fafc',
          maxHeight: 160,
          overflow: 'auto',
        }}>
          {uploadProgress.map((p) => (
            <div key={p.id || p.fileName} style={{ marginBottom: 8 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12, marginBottom: 2 }}>
                <span style={{ color: '#1e293b', maxWidth: 200, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {p.fileName}
                </span>
                <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                  <span style={{ color: p.error ? '#dc2626' : '#64748b' }}>
                    {p.error || (p.status === 'pending' ? 'Pending' : p.status === 'complete' || p.progress >= 100 ? 'Done' : `${p.progress}%`)}
                  </span>
                  {p.status === 'failed' && p.id && onRetry && (
                    <button onClick={() => onRetry(p.id!)} style={{ border: '1px solid #d1d5db', borderRadius: 4, background: '#fff', cursor: 'pointer', fontSize: 11, padding: '2px 6px' }}>
                      Retry
                    </button>
                  )}
                </div>
              </div>
              <div style={{ height: 4, background: '#e2e8f0', borderRadius: 2, overflow: 'hidden' }}>
                <div style={{
                  height: '100%',
                  width: p.progress < 100 ? `${p.progress}%` : '100%',
                  background: p.status === 'failed' || p.error ? '#dc2626' : p.status === 'complete' || p.progress === 100 ? '#16a34a' : '#2563eb',
                  transition: 'width 0.2s ease',
                }} />
              </div>
            </div>
          ))}
        </div>
      )}

      <input
        ref={inputRef}
        type="file"
        multiple
        style={{ display: 'none' }}
        onChange={handleFileInput}
      />
    </div>
  );
}

export function openFilePicker(inputRef: React.RefObject<HTMLInputElement>) {
  inputRef.current?.click();
}
