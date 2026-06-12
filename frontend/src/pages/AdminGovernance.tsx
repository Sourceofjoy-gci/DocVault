import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { governanceApi, workspacesApi } from '../api/client';
import type { RetentionCategory, Workspace } from '../types';

export default function AdminGovernance() {
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [workspaceId, setWorkspaceId] = useState('');
  const [categories, setCategories] = useState<RetentionCategory[]>([]);
  const [name, setName] = useState('');
  const [retentionDays, setRetentionDays] = useState(365);
  const [disposalAction, setDisposalAction] = useState<RetentionCategory['disposal_action']>('review');
  const [loading, setLoading] = useState(false);

  const loadWorkspaces = useCallback(async () => {
    const res = await workspacesApi.list();
    const items: Workspace[] = res.data.items || res.data || [];
    setWorkspaces(items);
    if (!workspaceId && items.length > 0) setWorkspaceId(items[0].id);
  }, [workspaceId]);

  const loadCategories = useCallback(async () => {
    if (!workspaceId) {
      setCategories([]);
      return;
    }
    setLoading(true);
    try {
      const res = await governanceApi.retention(workspaceId);
      setCategories(res.data || []);
    } catch {
      setCategories([]);
      toast.error('Retention categories could not be loaded');
    } finally {
      setLoading(false);
    }
  }, [workspaceId]);

  useEffect(() => {
    loadWorkspaces().catch(() => setWorkspaces([]));
  }, [loadWorkspaces]);

  useEffect(() => {
    loadCategories();
  }, [loadCategories]);

  const createCategory = async () => {
    const trimmed = name.trim();
    if (!trimmed || !workspaceId) return;
    try {
      await governanceApi.createRetention({
        name: trimmed,
        retention_days: retentionDays,
        disposal_action: disposalAction,
        workspace_id: workspaceId,
      });
      toast.success('Retention category created');
      setName('');
      setRetentionDays(365);
      setDisposalAction('review');
      await loadCategories();
    } catch {
      toast.error('Retention category could not be created');
    }
  };

  const updateAction = async (category: RetentionCategory, action: RetentionCategory['disposal_action']) => {
    try {
      await governanceApi.updateRetention(category.id, { disposal_action: action });
      await loadCategories();
    } catch {
      toast.error('Retention category could not be updated');
    }
  };

  const deleteCategory = async (category: RetentionCategory) => {
    if (!window.confirm(`Delete retention category "${category.name}"?`)) return;
    try {
      await governanceApi.deleteRetention(category.id);
      toast.success('Retention category deleted');
      await loadCategories();
    } catch {
      toast.error('Retention category could not be deleted');
    }
  };

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, marginBottom: 16 }}>
        <h2 style={{ margin: 0 }}>Governance</h2>
        <select value={workspaceId} onChange={(event) => setWorkspaceId(event.target.value)} style={{ padding: '8px 10px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 13 }}>
          <option value="">Choose workspace</option>
          {workspaces.map((workspace) => (
            <option key={workspace.id} value={workspace.id}>{workspace.name}</option>
          ))}
        </select>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) 150px 140px 90px', gap: 8, marginBottom: 16, alignItems: 'center' }}>
        <input value={name} onChange={(event) => setName(event.target.value)} placeholder="Category name" style={{ padding: '8px 10px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 13 }} />
        <input value={retentionDays} type="number" min={1} onChange={(event) => setRetentionDays(Number(event.target.value))} style={{ padding: '8px 10px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 13 }} />
        <select value={disposalAction} onChange={(event) => setDisposalAction(event.target.value as RetentionCategory['disposal_action'])} style={{ padding: '8px 10px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 13 }}>
          <option value="review">review</option>
          <option value="archive">archive</option>
          <option value="delete">delete</option>
        </select>
        <button onClick={createCategory} style={{ padding: '8px 12px', border: 'none', borderRadius: 6, background: '#2563eb', color: '#fff', cursor: 'pointer', fontSize: 13 }}>
          Add
        </button>
      </div>

      {loading ? (
        <p style={{ color: '#94a3b8' }}>Loading...</p>
      ) : categories.length === 0 ? (
        <p style={{ color: '#94a3b8' }}>No retention categories configured.</p>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          {categories.map((category) => (
            <div key={category.id} style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) 130px 140px 90px', gap: 8, alignItems: 'center', padding: '10px 12px', border: '1px solid #e5e7eb', borderRadius: 6 }}>
              <div style={{ minWidth: 0 }}>
                <div style={{ fontSize: 13, fontWeight: 600 }}>{category.name}</div>
                <div style={{ fontSize: 11, color: '#64748b' }}>{category.retention_days} days</div>
              </div>
              <span style={{ fontSize: 12 }}>{category.workspace_id ? 'Workspace' : 'Global'}</span>
              <select value={category.disposal_action} onChange={(event) => updateAction(category, event.target.value as RetentionCategory['disposal_action'])} style={{ padding: '6px 8px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 12 }}>
                <option value="review">review</option>
                <option value="archive">archive</option>
                <option value="delete">delete</option>
              </select>
              <button onClick={() => deleteCategory(category)} style={{ padding: '6px 10px', border: '1px solid #ef4444', borderRadius: 6, background: 'none', color: '#ef4444', cursor: 'pointer', fontSize: 12 }}>
                Delete
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
