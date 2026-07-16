import { useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { filesApi, foldersApi, usersApi } from '../api/client';
import type { User } from '../types';

interface OwnershipTransferDialogProps {
  open: boolean;
  resourceType: 'file' | 'folder';
  resourceId: string;
  onClose: () => void;
  onTransferred?: () => void;
}

export default function OwnershipTransferDialog({
  open,
  resourceType,
  resourceId,
  onClose,
  onTransferred,
}: OwnershipTransferDialogProps) {
  const [query, setQuery] = useState('');
  const [users, setUsers] = useState<User[]>([]);
  const [selectedUserId, setSelectedUserId] = useState('');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!open) return;
    usersApi.search(query)
      .then((response) => setUsers(response.data.users || []))
      .catch(() => setUsers([]));
  }, [open, query]);

  if (!open) return null;

  const transfer = async () => {
    if (!selectedUserId) return;
    setSaving(true);
    try {
      if (resourceType === 'file') {
        await filesApi.transferOwnership(resourceId, selectedUserId);
      } else {
        await foldersApi.transferOwnership(resourceId, selectedUserId);
      }
      toast.success('Ownership transferred');
      onTransferred?.();
      onClose();
    } catch {
      toast.error('Ownership could not be transferred');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div onKeyDown={(event) => event.key === 'Escape' && onClose()} style={{ position: 'fixed', inset: 0, background: 'rgba(15, 23, 42, 0.35)', zIndex: 50, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
      <div role="dialog" aria-modal="true" aria-labelledby="ownership-dialog-title" style={{ width: 420, background: '#fff', borderRadius: 8, boxShadow: '0 24px 60px rgba(15,23,42,0.24)' }}>
        <h2 id="ownership-dialog-title" style={{ padding: 16, margin: 0, borderBottom: '1px solid #f1f5f9', fontSize: 16, fontWeight: 600 }}>Transfer ownership</h2>
        <div style={{ padding: 16, display: 'flex', flexDirection: 'column', gap: 12 }}>
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search users"
            style={{ padding: '8px 10px', border: '1px solid #d1d5db', borderRadius: 6 }}
          />
          <select
            value={selectedUserId}
            onChange={(event) => setSelectedUserId(event.target.value)}
            style={{ padding: '8px 10px', border: '1px solid #d1d5db', borderRadius: 6 }}
          >
            <option value="">Select new owner</option>
            {users.map((user) => (
              <option key={user.id} value={user.id}>{user.display_name} - {user.email}</option>
            ))}
          </select>
        </div>
        <div style={{ padding: 16, borderTop: '1px solid #f1f5f9', display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
          <button onClick={onClose} style={{ padding: '7px 12px', border: '1px solid #d1d5db', borderRadius: 6, background: 'none', cursor: 'pointer' }}>
            Cancel
          </button>
          <button onClick={transfer} disabled={saving || !selectedUserId} style={{ padding: '7px 12px', border: '1px solid #2563eb', borderRadius: 6, background: '#2563eb', color: '#fff', cursor: 'pointer' }}>
            Transfer
          </button>
        </div>
      </div>
    </div>
  );
}
