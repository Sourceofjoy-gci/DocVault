import { useState } from 'react';
import type { CSSProperties } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import toast from 'react-hot-toast';
import { searchApi } from '../api/client';
import type { SearchParams } from '../api/client';
import type { SavedSearch } from '../types';

interface AdvancedSearchDialogProps {
  isOpen: boolean;
  query: string;
  filters: SearchParams;
  onClose: () => void;
  onApply: (filters: SearchParams) => void;
}

export default function AdvancedSearchDialog({ isOpen, query, filters, onClose, onApply }: AdvancedSearchDialogProps) {
  const qc = useQueryClient();
  const [draft, setDraft] = useState<SearchParams>(filters);
  const [name, setName] = useState('');

  const { data: saved = [] } = useQuery({
    queryKey: ['saved-searches'],
    queryFn: async (): Promise<SavedSearch[]> => {
      const res = await searchApi.saved();
      return res.data;
    },
    enabled: isOpen,
  });

  const saveSearch = useMutation({
    mutationFn: () => searchApi.createSaved({ name, query, filters: draft as Record<string, unknown> }),
    onSuccess: () => {
      setName('');
      qc.invalidateQueries({ queryKey: ['saved-searches'] });
      toast.success('Saved search created');
    },
    onError: () => toast.error('Could not save search'),
  });

  const deleteSearch = useMutation({
    mutationFn: (id: string) => searchApi.deleteSaved(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['saved-searches'] }),
  });

  if (!isOpen) return null;

  return (
    <div
      style={{ position: 'fixed', inset: 0, background: 'rgba(15,23,42,0.35)', zIndex: 110, display: 'flex', alignItems: 'center', justifyContent: 'center' }}
      onClick={(e) => e.target === e.currentTarget && onClose()}
      onKeyDown={(e) => e.key === 'Escape' && onClose()}
    >
      <div role="dialog" aria-modal="true" aria-labelledby="advanced-search-title" style={{ width: 640, maxWidth: '94vw', background: '#fff', borderRadius: 8, boxShadow: '0 18px 44px rgba(15,23,42,0.22)' }}>
        <h2 id="advanced-search-title" style={{ padding: 16, margin: 0, borderBottom: '1px solid #e5e7eb', fontSize: 16 }}>Advanced search</h2>
        <div style={{ padding: 16, display: 'grid', gap: 12 }}>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
            <input placeholder="Owner user id" value={draft.owner || ''} onChange={(e) => setDraft({ ...draft, owner: e.target.value || undefined })} style={inputStyle} />
            <input placeholder="MIME type" value={draft.type || ''} onChange={(e) => setDraft({ ...draft, type: e.target.value || undefined })} style={inputStyle} />
            <input placeholder="Workspace id" value={draft.workspace || ''} onChange={(e) => setDraft({ ...draft, workspace: e.target.value || undefined })} style={inputStyle} />
            <input placeholder="Folder id" value={draft.folder || ''} onChange={(e) => setDraft({ ...draft, folder: e.target.value || undefined })} style={inputStyle} />
            <input placeholder="Tags, comma-separated" value={draft.tags || ''} onChange={(e) => setDraft({ ...draft, tags: e.target.value || undefined })} style={inputStyle} />
            <input placeholder="Sort" value={draft.sort || 'relevance'} onChange={(e) => setDraft({ ...draft, sort: e.target.value || undefined })} style={inputStyle} />
            <input type="number" placeholder="Min bytes" value={draft.size_min ?? ''} onChange={(e) => setDraft({ ...draft, size_min: e.target.value ? Number(e.target.value) : undefined })} style={inputStyle} />
            <input type="number" placeholder="Max bytes" value={draft.size_max ?? ''} onChange={(e) => setDraft({ ...draft, size_max: e.target.value ? Number(e.target.value) : undefined })} style={inputStyle} />
            <input type="date" value={draft.date_from || ''} onChange={(e) => setDraft({ ...draft, date_from: e.target.value || undefined })} style={inputStyle} />
            <input type="date" value={draft.date_to || ''} onChange={(e) => setDraft({ ...draft, date_to: e.target.value || undefined })} style={inputStyle} />
          </div>

          <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
            <button onClick={onClose} style={secondaryButton}>Cancel</button>
            <button onClick={() => { onApply(draft); onClose(); }} style={primaryButton}>Apply</button>
          </div>

          <div style={{ borderTop: '1px solid #e5e7eb', paddingTop: 12, display: 'grid', gap: 8 }}>
            <div style={{ display: 'flex', gap: 8 }}>
              <input placeholder="Saved search name" value={name} onChange={(e) => setName(e.target.value)} style={{ ...inputStyle, flex: 1 }} />
              <button onClick={() => name.trim() && saveSearch.mutate()} style={primaryButton}>Save</button>
            </div>
            {saved.map((item) => (
              <div key={item.id} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', border: '1px solid #e5e7eb', borderRadius: 6, padding: 8 }}>
                <button onClick={() => { onApply({ q: item.query, ...(item.filters as SearchParams) }); onClose(); }} style={{ border: 'none', background: 'none', cursor: 'pointer', color: '#0f172a', fontSize: 13 }}>
                  {item.name}
                </button>
                <button onClick={() => deleteSearch.mutate(item.id)} style={dangerButton}>Delete</button>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

const inputStyle: CSSProperties = {
  border: '1px solid #d1d5db',
  borderRadius: 6,
  padding: '8px 10px',
  fontSize: 13,
};

const primaryButton: CSSProperties = {
  border: 'none',
  borderRadius: 6,
  background: '#2563eb',
  color: '#fff',
  padding: '8px 12px',
  cursor: 'pointer',
  fontSize: 13,
};

const secondaryButton: CSSProperties = {
  border: '1px solid #d1d5db',
  borderRadius: 6,
  background: '#fff',
  padding: '8px 12px',
  cursor: 'pointer',
  fontSize: 13,
};

const dangerButton: CSSProperties = {
  border: '1px solid #fecaca',
  borderRadius: 6,
  background: '#fef2f2',
  color: '#b91c1c',
  padding: '4px 8px',
  cursor: 'pointer',
  fontSize: 12,
};
