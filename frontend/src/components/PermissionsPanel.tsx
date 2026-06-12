import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { permissionsApi } from '../api/client';
import type { PermissionLevel, ResourcePermission } from '../types';

const permissionLevels: PermissionLevel[] = [
  'viewer',
  'commenter',
  'downloader',
  'contributor',
  'editor',
  'manager',
];

interface PermissionsPanelProps {
  resourceType: 'file' | 'folder' | 'workspace';
  resourceId: string;
  refreshKey?: number;
  onChanged?: () => void;
}

export default function PermissionsPanel({
  resourceType,
  resourceId,
  refreshKey = 0,
  onChanged,
}: PermissionsPanelProps) {
  const [permissions, setPermissions] = useState<ResourcePermission[]>([]);
  const [loading, setLoading] = useState(false);
  const [savingId, setSavingId] = useState<string | null>(null);

  const loadPermissions = useCallback(async () => {
    setLoading(true);
    try {
      const res = await permissionsApi.list(resourceType, resourceId);
      setPermissions(res.data || []);
    } catch {
      setPermissions([]);
    } finally {
      setLoading(false);
    }
  }, [resourceId, resourceType]);

  useEffect(() => {
    loadPermissions();
  }, [loadPermissions, refreshKey]);

  const updateLevel = async (permission: ResourcePermission, permissionLevel: PermissionLevel) => {
    setSavingId(permission.id);
    try {
      await permissionsApi.grant({
        subject_type: permission.subject_type,
        subject_id: permission.subject_id,
        resource_type: resourceType,
        resource_id: resourceId,
        permission_level: permissionLevel,
      });
      toast.success('Permission updated');
      await loadPermissions();
      onChanged?.();
    } catch {
      toast.error('Could not update permission');
    } finally {
      setSavingId(null);
    }
  };

  const revoke = async (permission: ResourcePermission) => {
    setSavingId(permission.id);
    try {
      await permissionsApi.revoke(permission.id);
      toast.success('Permission revoked');
      await loadPermissions();
      onChanged?.();
    } catch {
      toast.error('Could not revoke permission');
    } finally {
      setSavingId(null);
    }
  };

  return (
    <div style={{ borderTop: '1px solid #e5e7eb', paddingTop: 16, marginTop: 16 }}>
      <div style={{ fontSize: 13, fontWeight: 600, marginBottom: 10 }}>Direct permissions</div>
      {loading ? (
        <div style={{ fontSize: 12, color: '#94a3b8' }}>Loading permissions...</div>
      ) : permissions.length === 0 ? (
        <div style={{ fontSize: 12, color: '#94a3b8' }}>No direct permissions have been granted.</div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
          {permissions.map((permission) => (
            <div
              key={permission.id}
              style={{
                display: 'grid',
                gridTemplateColumns: 'minmax(0, 1fr) 140px 76px',
                gap: 8,
                alignItems: 'center',
                border: '1px solid #e5e7eb',
                borderRadius: 6,
                padding: 8,
              }}
            >
              <div style={{ minWidth: 0 }}>
                <div style={{ fontSize: 12, fontWeight: 600, textTransform: 'capitalize' }}>{permission.subject_type}</div>
                <div style={{ fontSize: 11, color: '#64748b', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {permission.subject_id}
                </div>
              </div>
              <select
                value={permission.permission_level}
                disabled={savingId === permission.id}
                onChange={(event) => updateLevel(permission, event.target.value as PermissionLevel)}
                style={{ width: '100%', padding: '6px 8px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 12 }}
              >
                {permissionLevels.map((level) => (
                  <option key={level} value={level}>{level}</option>
                ))}
              </select>
              <button
                onClick={() => revoke(permission)}
                disabled={savingId === permission.id}
                style={{ padding: '6px 8px', border: '1px solid #ef4444', borderRadius: 6, background: 'none', color: '#ef4444', cursor: savingId ? 'default' : 'pointer', fontSize: 12 }}
              >
                Revoke
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
