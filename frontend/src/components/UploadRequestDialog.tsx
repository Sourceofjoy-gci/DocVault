import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import toast from 'react-hot-toast';
import { uploadRequestsApi } from '../api/client';
import type { Folder, UploadRequest } from '../types';

interface UploadRequestDialogProps {
  isOpen: boolean;
  folder: Folder | null;
  onClose: () => void;
}

export default function UploadRequestDialog({ isOpen, folder, onClose }: UploadRequestDialogProps) {
  const qc = useQueryClient();
  const [title, setTitle] = useState('');
  const [expiresAt, setExpiresAt] = useState('');
  const [maxUses, setMaxUses] = useState('');
  const [createdUrl, setCreatedUrl] = useState('');

  const { data: requests = [], isLoading } = useQuery({
    queryKey: ['upload-requests', folder?.id],
    queryFn: async (): Promise<UploadRequest[]> => {
      if (!folder) return [];
      const res = await uploadRequestsApi.list(folder.id);
      return res.data;
    },
    enabled: isOpen && !!folder,
  });

  const createRequest = useMutation({
    mutationFn: async () => {
      if (!folder) throw new Error('No folder selected');
      const res = await uploadRequestsApi.create({
        folder_id: folder.id,
        title: title.trim() || undefined,
        expires_at: expiresAt ? new Date(expiresAt).toISOString() : undefined,
        max_uses: maxUses ? Number(maxUses) : undefined,
      });
      return res.data as UploadRequest;
    },
    onSuccess: (request) => {
      const url = request.upload_url ? `${window.location.origin}${request.upload_url}` : '';
      setCreatedUrl(url);
      setTitle('');
      setExpiresAt('');
      setMaxUses('');
      qc.invalidateQueries({ queryKey: ['upload-requests', folder?.id] });
      toast.success('Upload request created');
    },
    onError: () => toast.error('Could not create upload request'),
  });

  const disableRequest = useMutation({
    mutationFn: (id: string) => uploadRequestsApi.disable(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['upload-requests', folder?.id] });
      toast.success('Upload request disabled');
    },
    onError: () => toast.error('Could not disable upload request'),
  });

  if (!isOpen || !folder) return null;

  return (
    <div
      style={{
        position: 'fixed', inset: 0, background: 'rgba(15,23,42,0.35)', zIndex: 120,
        display: 'flex', alignItems: 'center', justifyContent: 'center',
      }}
      onClick={(e) => e.target === e.currentTarget && onClose()}
      onKeyDown={(e) => e.key === 'Escape' && onClose()}
    >
      <div role="dialog" aria-modal="true" aria-labelledby="upload-requests-title" style={{ width: 560, maxWidth: '92vw', background: '#fff', borderRadius: 8, boxShadow: '0 20px 45px rgba(15,23,42,0.22)', overflow: 'hidden' }}>
        <div style={{ padding: '16px 18px', borderBottom: '1px solid #e5e7eb' }}>
          <h2 id="upload-requests-title" style={{ fontSize: 16, fontWeight: 700, color: '#0f172a', margin: 0 }}>Upload requests</h2>
          <div style={{ fontSize: 12, color: '#64748b', marginTop: 2 }}>{folder.name}</div>
        </div>

        <div style={{ padding: 18, display: 'grid', gap: 12 }}>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 170px 100px', gap: 8 }}>
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Title"
              style={{ border: '1px solid #d1d5db', borderRadius: 6, padding: '8px 10px', fontSize: 13 }}
            />
            <input
              type="datetime-local"
              value={expiresAt}
              onChange={(e) => setExpiresAt(e.target.value)}
              style={{ border: '1px solid #d1d5db', borderRadius: 6, padding: '8px 10px', fontSize: 13 }}
            />
            <input
              type="number"
              min={1}
              value={maxUses}
              onChange={(e) => setMaxUses(e.target.value)}
              placeholder="Max"
              style={{ border: '1px solid #d1d5db', borderRadius: 6, padding: '8px 10px', fontSize: 13 }}
            />
          </div>
          <button
            onClick={() => createRequest.mutate()}
            disabled={createRequest.isPending}
            style={{ justifySelf: 'start', border: 'none', borderRadius: 6, background: '#2563eb', color: '#fff', padding: '8px 12px', cursor: 'pointer', fontSize: 13 }}
          >
            Create link
          </button>

          {createdUrl && (
            <input
              readOnly
              value={createdUrl}
              onFocus={(e) => e.currentTarget.select()}
              style={{ border: '1px solid #bfdbfe', borderRadius: 6, padding: '8px 10px', fontSize: 13, background: '#eff6ff', color: '#1e3a8a' }}
            />
          )}

          <div style={{ borderTop: '1px solid #e5e7eb', paddingTop: 12 }}>
            {isLoading ? (
              <div style={{ color: '#64748b', fontSize: 13 }}>Loading...</div>
            ) : requests.length === 0 ? (
              <div style={{ color: '#64748b', fontSize: 13 }}>No upload requests</div>
            ) : (
              <div style={{ display: 'grid', gap: 8 }}>
                {requests.map((request) => (
                  <div key={request.id} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', border: '1px solid #e5e7eb', borderRadius: 6, padding: 10 }}>
                    <div>
                      <div style={{ fontSize: 13, fontWeight: 600, color: '#0f172a' }}>{request.title || 'Untitled request'}</div>
                      <div style={{ fontSize: 12, color: '#64748b' }}>
                        {request.use_count}{request.max_uses ? `/${request.max_uses}` : ''} uploads - {request.is_active ? 'Active' : 'Disabled'}
                      </div>
                    </div>
                    {request.is_active && (
                      <button
                        onClick={() => disableRequest.mutate(request.id)}
                        style={{ border: '1px solid #fecaca', borderRadius: 6, background: '#fef2f2', color: '#b91c1c', padding: '6px 10px', cursor: 'pointer', fontSize: 12 }}
                      >
                        Disable
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
