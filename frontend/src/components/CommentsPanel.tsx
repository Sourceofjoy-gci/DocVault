import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { commentsApi } from '../api/client';
import type { Comment, FileRecord } from '../types';

interface CommentsPanelProps {
  file: FileRecord;
  onCommentAdded?: () => void;
}

function formatDate(value: string) {
  return new Date(value).toLocaleString();
}

export default function CommentsPanel({ file, onCommentAdded }: CommentsPanelProps) {
  const [comments, setComments] = useState<Comment[]>([]);
  const [body, setBody] = useState('');
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const response = await commentsApi.list(file.id);
      setComments(response.data || []);
    } catch {
      setComments([]);
    } finally {
      setLoading(false);
    }
  }, [file.id]);

  useEffect(() => {
    load();
  }, [load]);

  const submit = async () => {
    const nextBody = body.trim();
    if (!nextBody) return;
    setSaving(true);
    try {
      await commentsApi.create(file.id, nextBody);
      setBody('');
      toast.success('Comment added');
      await load();
      onCommentAdded?.();
    } catch {
      toast.error('Comment could not be added');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
      <div>
        <textarea
          value={body}
          onChange={(event) => setBody(event.target.value)}
          placeholder="Add a comment. Mention people with @email@example.com"
          rows={3}
          style={{
            width: '100%',
            resize: 'vertical',
            padding: '8px 10px',
            border: '1px solid #d1d5db',
            borderRadius: 6,
            fontSize: 12,
            boxSizing: 'border-box',
          }}
        />
        <button
          onClick={submit}
          disabled={saving || !body.trim()}
          style={{
            marginTop: 6,
            padding: '5px 12px',
            border: '1px solid #2563eb',
            borderRadius: 5,
            background: saving || !body.trim() ? '#93c5fd' : '#2563eb',
            color: '#fff',
            cursor: saving || !body.trim() ? 'default' : 'pointer',
            fontSize: 12,
          }}
        >
          Comment
        </button>
      </div>

      {loading ? (
        <p style={{ color: '#94a3b8' }}>Loading comments...</p>
      ) : comments.length === 0 ? (
        <p style={{ color: '#94a3b8' }}>No comments yet.</p>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          {comments.map((comment) => (
            <div key={comment.id} style={{ borderBottom: '1px solid #f1f5f9', paddingBottom: 10 }}>
              <div style={{ color: '#64748b', fontSize: 11, marginBottom: 4 }}>
                {formatDate(comment.created_at)}
              </div>
              <div style={{ color: '#111827', whiteSpace: 'pre-wrap', lineHeight: 1.4 }}>{comment.body}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
