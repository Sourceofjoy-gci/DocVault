import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { tagsApi } from '../api/client';
import type { FileRecord, Tag } from '../types';

interface TagEditorProps {
  file: FileRecord;
}

export default function TagEditor({ file }: TagEditorProps) {
  const [tags, setTags] = useState<Tag[]>([]);
  const [tagName, setTagName] = useState('');
  const [loading, setLoading] = useState(false);

  const loadTags = useCallback(async () => {
    setLoading(true);
    try {
      const res = await tagsApi.fileTags(file.id);
      setTags(res.data || []);
    } catch {
      setTags([]);
    } finally {
      setLoading(false);
    }
  }, [file.id]);

  useEffect(() => {
    loadTags();
  }, [loadTags]);

  const addTag = async () => {
    const name = tagName.trim();
    if (!name) return;
    try {
      const res = await tagsApi.addToFile(file.id, name);
      setTags(res.data || []);
      setTagName('');
      toast.success('Tag added');
    } catch {
      toast.error('Tag could not be added');
    }
  };

  const removeTag = async (tag: Tag) => {
    try {
      await tagsApi.removeFromFile(file.id, tag.id);
      await loadTags();
      toast.success('Tag removed');
    } catch {
      toast.error('Tag could not be removed');
    }
  };

  return (
    <div style={{ borderTop: '1px solid #f1f5f9', paddingTop: 12 }}>
      <div style={{ fontSize: 13, fontWeight: 600, marginBottom: 8 }}>Tags</div>
      {loading ? (
        <p style={{ color: '#94a3b8' }}>Loading tags...</p>
      ) : (
        <>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginBottom: 8 }}>
            {tags.map((tag) => (
              <button
                key={tag.id}
                onClick={() => removeTag(tag)}
                title="Remove tag"
                style={{ border: '1px solid #bfdbfe', background: '#eff6ff', color: '#1d4ed8', borderRadius: 6, padding: '4px 8px', cursor: 'pointer', fontSize: 11 }}
              >
                {tag.name} x
              </button>
            ))}
            {tags.length === 0 && <span style={{ color: '#94a3b8' }}>No tags.</span>}
          </div>
          <div style={{ display: 'flex', gap: 6 }}>
            <input
              value={tagName}
              onChange={(event) => setTagName(event.target.value)}
              onKeyDown={(event) => { if (event.key === 'Enter') addTag(); }}
              placeholder="Add tag"
              style={{ flex: 1, minWidth: 0, padding: '6px 8px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 12 }}
            />
            <button onClick={addTag} style={{ padding: '6px 10px', border: 'none', borderRadius: 6, background: '#2563eb', color: '#fff', cursor: 'pointer', fontSize: 12 }}>
              Add
            </button>
          </div>
        </>
      )}
    </div>
  );
}
