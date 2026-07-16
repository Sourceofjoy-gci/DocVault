import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { permissionsApi, usersApi } from '../api/client';
import type { Group, PermissionLevel, User } from '../types';
import PermissionsPanel from './PermissionsPanel';

export interface ShareTarget {
  id: string;
  name: string;
  type: 'file' | 'folder';
}

interface ShareDialogProps {
  isOpen: boolean;
  target: ShareTarget | null;
  onClose: () => void;
}

const permissionLevels: PermissionLevel[] = [
  'viewer',
  'commenter',
  'downloader',
  'contributor',
  'editor',
  'manager',
];

export default function ShareDialog({ isOpen, target, onClose }: ShareDialogProps) {
  const [mode, setMode] = useState<'user' | 'group'>('user');
  const [query, setQuery] = useState('');
  const [users, setUsers] = useState<User[]>([]);
  const [groups, setGroups] = useState<Group[]>([]);
  const [selectedSubjectId, setSelectedSubjectId] = useState('');
  const [permissionLevel, setPermissionLevel] = useState<PermissionLevel>('viewer');
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [refreshKey, setRefreshKey] = useState(0);

  const loadUsers = useCallback(async (search: string) => {
    const res = await usersApi.search(search, 20);
    setUsers(res.data.users || []);
  }, []);

  const loadGroups = useCallback(async () => {
    const res = await permissionsApi.groups();
    setGroups(res.data || []);
  }, []);

  useEffect(() => {
    if (!isOpen) return;
    setMode('user');
    setQuery('');
    setSelectedSubjectId('');
    setPermissionLevel('viewer');
    setRefreshKey((value) => value + 1);
    setLoading(true);
    Promise.allSettled([loadUsers(''), loadGroups()])
      .then((results) => {
        if (results.some((result) => result.status === 'rejected')) {
          toast.error('Some share targets could not be loaded');
        }
      })
      .finally(() => setLoading(false));
  }, [isOpen, loadGroups, loadUsers]);

  useEffect(() => {
    if (!isOpen || mode !== 'user') return;
    const handle = window.setTimeout(() => {
      loadUsers(query).catch(() => setUsers([]));
    }, 250);
    return () => window.clearTimeout(handle);
  }, [isOpen, loadUsers, mode, query]);

  if (!isOpen || !target) return null;

  const subjectOptions = mode === 'user' ? users : groups;

  const grant = async () => {
    if (!selectedSubjectId) {
      toast.error(`Choose a ${mode}`);
      return;
    }
    setSaving(true);
    try {
      await permissionsApi.grant({
        subject_type: mode,
        subject_id: selectedSubjectId,
        resource_type: target.type,
        resource_id: target.id,
        permission_level: permissionLevel,
      });
      toast.success('Permission granted');
      setSelectedSubjectId('');
      setRefreshKey((value) => value + 1);
    } catch {
      toast.error('Could not grant permission');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      style={{
        position: 'fixed',
        inset: 0,
        background: 'rgba(15, 23, 42, 0.42)',
        zIndex: 150,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        padding: 16,
      }}
      onClick={(event) => event.target === event.currentTarget && onClose()}
      onKeyDown={(event) => event.key === 'Escape' && onClose()}
    >
      <div role="dialog" aria-modal="true" aria-labelledby="share-dialog-title" style={{ width: 'min(620px, 100%)', maxHeight: '88vh', overflow: 'auto', background: '#fff', borderRadius: 8, padding: 20, boxShadow: '0 20px 50px rgba(15,23,42,0.25)' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12, marginBottom: 16 }}>
          <div style={{ minWidth: 0 }}>
            <h2 id="share-dialog-title" style={{ fontSize: 16, fontWeight: 700, margin: 0 }}>Share {target.type}</h2>
            <div style={{ fontSize: 12, color: '#64748b', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{target.name}</div>
          </div>
          <button
            onClick={onClose}
            aria-label="Close share dialog"
            style={{ width: 32, height: 32, border: '1px solid #d1d5db', borderRadius: 6, background: 'none', cursor: 'pointer', fontSize: 18, lineHeight: 1 }}
          >
            x
          </button>
        </div>

        <div style={{ display: 'inline-flex', border: '1px solid #d1d5db', borderRadius: 6, overflow: 'hidden', marginBottom: 12 }}>
          {(['user', 'group'] as const).map((option) => (
            <button
              key={option}
              onClick={() => { setMode(option); setSelectedSubjectId(''); }}
              style={{
                padding: '7px 14px',
                border: 'none',
                background: mode === option ? '#2563eb' : '#fff',
                color: mode === option ? '#fff' : '#334155',
                cursor: 'pointer',
                fontSize: 12,
                textTransform: 'capitalize',
              }}
            >
              {option}
            </button>
          ))}
        </div>

        {mode === 'user' && (
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search people by name or email"
            style={{ width: '100%', boxSizing: 'border-box', padding: '8px 10px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 13, marginBottom: 10 }}
          />
        )}

        <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) 150px 96px', gap: 8, alignItems: 'center' }}>
          <select
            value={selectedSubjectId}
            onChange={(event) => setSelectedSubjectId(event.target.value)}
            disabled={loading}
            style={{ minWidth: 0, padding: '8px 10px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 13 }}
          >
            <option value="">Choose {mode}</option>
            {subjectOptions.map((option) => (
              <option key={option.id} value={option.id}>
                {'email' in option ? `${option.display_name} (${option.email})` : option.name}
              </option>
            ))}
          </select>
          <select
            value={permissionLevel}
            onChange={(event) => setPermissionLevel(event.target.value as PermissionLevel)}
            style={{ padding: '8px 10px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 13 }}
          >
            {permissionLevels.map((level) => (
              <option key={level} value={level}>{level}</option>
            ))}
          </select>
          <button
            onClick={grant}
            disabled={saving || loading}
            style={{ padding: '8px 12px', border: 'none', borderRadius: 6, background: '#2563eb', color: '#fff', cursor: saving || loading ? 'default' : 'pointer', fontSize: 13 }}
          >
            Share
          </button>
        </div>

        <PermissionsPanel
          resourceType={target.type}
          resourceId={target.id}
          refreshKey={refreshKey}
          onChanged={() => setRefreshKey((value) => value + 1)}
        />
      </div>
    </div>
  );
}
