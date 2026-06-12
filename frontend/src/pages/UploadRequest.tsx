import { useEffect, useRef, useState } from 'react';
import { useParams } from 'react-router-dom';
import { uploadRequestsApi } from '../api/client';

interface PublicUploadRequest {
  title: string | null;
  expires_at: string | null;
  max_uses: number | null;
  use_count: number;
  is_active: boolean;
}

export default function UploadRequest() {
  const { token = '' } = useParams<{ token: string }>();
  const inputRef = useRef<HTMLInputElement>(null);
  const [info, setInfo] = useState<PublicUploadRequest | null>(null);
  const [error, setError] = useState('');
  const [progress, setProgress] = useState(0);
  const [isUploading, setIsUploading] = useState(false);
  const [uploadedName, setUploadedName] = useState('');

  useEffect(() => {
    let mounted = true;
    uploadRequestsApi.publicInfo(token)
      .then((res) => {
        if (mounted) setInfo(res.data);
      })
      .catch((err) => {
        if (mounted) setError(err.response?.data?.detail || 'Upload link is not available');
      });
    return () => { mounted = false; };
  }, [token]);

  const uploadFile = async (file: File) => {
    setError('');
    setProgress(0);
    setUploadedName('');
    setIsUploading(true);
    try {
      const res = await uploadRequestsApi.publicUpload(token, file, setProgress);
      setUploadedName(res.data.name);
      setProgress(100);
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Upload failed');
    } finally {
      setIsUploading(false);
    }
  };

  return (
    <div style={{ minHeight: '100vh', background: '#f8fafc', fontFamily: 'system-ui, sans-serif', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 24 }}>
      <main style={{ width: 480, maxWidth: '100%', background: '#fff', border: '1px solid #e5e7eb', borderRadius: 8, padding: 24, boxShadow: '0 12px 30px rgba(15,23,42,0.08)' }}>
        <div style={{ fontSize: 20, fontWeight: 700, color: '#0f172a', marginBottom: 6 }}>
          {info?.title || 'Upload files'}
        </div>
        <div style={{ fontSize: 13, color: '#64748b', marginBottom: 18 }}>
          {info?.max_uses ? `${info.use_count}/${info.max_uses} uploads used` : 'Secure upload request'}
        </div>

        {error ? (
          <div style={{ border: '1px solid #fecaca', borderRadius: 6, background: '#fef2f2', color: '#991b1b', padding: 12, fontSize: 13 }}>
            {error}
          </div>
        ) : (
          <>
            <button
              onClick={() => inputRef.current?.click()}
              disabled={!info || isUploading}
              style={{ width: '100%', border: 'none', borderRadius: 6, background: '#2563eb', color: '#fff', padding: '10px 12px', cursor: !info || isUploading ? 'not-allowed' : 'pointer', fontSize: 14 }}
            >
              {isUploading ? 'Uploading...' : 'Choose file'}
            </button>
            <input
              ref={inputRef}
              type="file"
              style={{ display: 'none' }}
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) uploadFile(file);
                e.target.value = '';
              }}
            />
            {(isUploading || progress > 0) && (
              <div style={{ marginTop: 14 }}>
                <div style={{ height: 6, background: '#e2e8f0', borderRadius: 3, overflow: 'hidden' }}>
                  <div style={{ height: '100%', width: `${progress}%`, background: '#2563eb', transition: 'width 0.2s ease' }} />
                </div>
              </div>
            )}
            {uploadedName && (
              <div style={{ marginTop: 12, border: '1px solid #bbf7d0', background: '#f0fdf4', color: '#166534', borderRadius: 6, padding: 10, fontSize: 13 }}>
                Uploaded {uploadedName}
              </div>
            )}
          </>
        )}
      </main>
    </div>
  );
}
