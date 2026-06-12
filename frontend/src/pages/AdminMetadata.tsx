import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { metadataApi, workspacesApi } from '../api/client';
import type { MetadataField, Workspace } from '../types';

const fieldTypes: MetadataField['field_type'][] = ['text', 'number', 'date', 'select', 'bool'];

export default function AdminMetadata() {
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [workspaceId, setWorkspaceId] = useState('');
  const [fields, setFields] = useState<MetadataField[]>([]);
  const [name, setName] = useState('');
  const [fieldType, setFieldType] = useState<MetadataField['field_type']>('text');
  const [isRequired, setIsRequired] = useState(false);
  const [options, setOptions] = useState('');
  const [loading, setLoading] = useState(false);

  const loadWorkspaces = useCallback(async () => {
    const res = await workspacesApi.list();
    const items: Workspace[] = res.data.items || res.data || [];
    setWorkspaces(items);
    if (!workspaceId && items.length > 0) setWorkspaceId(items[0].id);
  }, [workspaceId]);

  const loadFields = useCallback(async () => {
    if (!workspaceId) {
      setFields([]);
      return;
    }
    setLoading(true);
    try {
      const res = await metadataApi.fields(workspaceId);
      setFields(res.data || []);
    } catch {
      setFields([]);
      toast.error('Metadata fields could not be loaded');
    } finally {
      setLoading(false);
    }
  }, [workspaceId]);

  useEffect(() => {
    loadWorkspaces().catch(() => setWorkspaces([]));
  }, [loadWorkspaces]);

  useEffect(() => {
    loadFields();
  }, [loadFields]);

  const createField = async () => {
    const trimmed = name.trim();
    if (!trimmed || !workspaceId) return;
    const validation_rules =
      fieldType === 'select' && options.trim()
        ? { options: options.split(',').map((option) => option.trim()).filter(Boolean) }
        : null;
    try {
      await metadataApi.createField({
        name: trimmed,
        field_type: fieldType,
        is_required: isRequired,
        workspace_id: workspaceId,
        validation_rules,
      });
      toast.success('Metadata field created');
      setName('');
      setOptions('');
      setIsRequired(false);
      await loadFields();
    } catch {
      toast.error('Metadata field could not be created');
    }
  };

  const toggleRequired = async (field: MetadataField) => {
    try {
      await metadataApi.updateField(field.id, { is_required: !field.is_required });
      await loadFields();
    } catch {
      toast.error('Metadata field could not be updated');
    }
  };

  const deleteField = async (field: MetadataField) => {
    if (!window.confirm(`Delete metadata field "${field.name}"?`)) return;
    try {
      await metadataApi.deleteField(field.id);
      toast.success('Metadata field deleted');
      await loadFields();
    } catch {
      toast.error('Metadata field could not be deleted');
    }
  };

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, marginBottom: 16 }}>
        <h2 style={{ margin: 0 }}>Metadata</h2>
        <select value={workspaceId} onChange={(event) => setWorkspaceId(event.target.value)} style={{ padding: '8px 10px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 13 }}>
          <option value="">Choose workspace</option>
          {workspaces.map((workspace) => (
            <option key={workspace.id} value={workspace.id}>{workspace.name}</option>
          ))}
        </select>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) 120px 120px minmax(0, 1fr) 90px', gap: 8, marginBottom: 16, alignItems: 'center' }}>
        <input value={name} onChange={(event) => setName(event.target.value)} placeholder="Field name" style={{ padding: '8px 10px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 13 }} />
        <select value={fieldType} onChange={(event) => setFieldType(event.target.value as MetadataField['field_type'])} style={{ padding: '8px 10px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 13 }}>
          {fieldTypes.map((type) => <option key={type} value={type}>{type}</option>)}
        </select>
        <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 13 }}>
          <input type="checkbox" checked={isRequired} onChange={(event) => setIsRequired(event.target.checked)} />
          Required
        </label>
        <input value={options} onChange={(event) => setOptions(event.target.value)} disabled={fieldType !== 'select'} placeholder="Select options, comma separated" style={{ padding: '8px 10px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 13 }} />
        <button onClick={createField} style={{ padding: '8px 12px', border: 'none', borderRadius: 6, background: '#2563eb', color: '#fff', cursor: 'pointer', fontSize: 13 }}>
          Add
        </button>
      </div>

      {loading ? (
        <p style={{ color: '#94a3b8' }}>Loading...</p>
      ) : fields.length === 0 ? (
        <p style={{ color: '#94a3b8' }}>No metadata fields configured.</p>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          {fields.map((field) => (
            <div key={field.id} style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) 120px 120px 90px', gap: 8, alignItems: 'center', padding: '10px 12px', border: '1px solid #e5e7eb', borderRadius: 6 }}>
              <div style={{ minWidth: 0 }}>
                <div style={{ fontSize: 13, fontWeight: 600 }}>{field.name}</div>
                <div style={{ fontSize: 11, color: '#64748b' }}>{field.workspace_id ? 'Workspace field' : 'Global field'}</div>
              </div>
              <span style={{ fontSize: 12, color: '#475569' }}>{field.field_type}</span>
              <button onClick={() => toggleRequired(field)} style={{ padding: '6px 10px', border: '1px solid #d1d5db', borderRadius: 6, background: field.is_required ? '#fef3c7' : '#fff', cursor: 'pointer', fontSize: 12 }}>
                {field.is_required ? 'Required' : 'Optional'}
              </button>
              <button onClick={() => deleteField(field)} style={{ padding: '6px 10px', border: '1px solid #ef4444', borderRadius: 6, background: 'none', color: '#ef4444', cursor: 'pointer', fontSize: 12 }}>
                Delete
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
