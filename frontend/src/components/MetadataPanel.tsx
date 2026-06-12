import { useCallback, useEffect, useMemo, useState } from 'react';
import toast from 'react-hot-toast';
import { foldersApi, metadataApi } from '../api/client';
import type { FileRecord, MetadataField, MetadataValue } from '../types';

interface MetadataPanelProps {
  file: FileRecord;
}

export default function MetadataPanel({ file }: MetadataPanelProps) {
  const [fields, setFields] = useState<MetadataField[]>([]);
  const [values, setValues] = useState<MetadataValue[]>([]);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(false);
  const [savingFieldId, setSavingFieldId] = useState<string | null>(null);

  const valueByField = useMemo(() => {
    const map = new Map<string, MetadataValue>();
    values.forEach((value) => map.set(value.field_id, value));
    return map;
  }, [values]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const folderRes = await foldersApi.get(file.folder_id);
      const workspaceId = folderRes.data.workspace_id;
      const [fieldsRes, valuesRes] = await Promise.all([
        metadataApi.fields(workspaceId),
        metadataApi.fileValues(file.id),
      ]);
      const loadedFields: MetadataField[] = fieldsRes.data || [];
      const loadedValues: MetadataValue[] = valuesRes.data || [];
      setFields(loadedFields);
      setValues(loadedValues);
      const nextDrafts: Record<string, string> = {};
      loadedFields.forEach((field) => {
        const existing = loadedValues.find((value) => value.field_id === field.id);
        nextDrafts[field.id] = existing?.value == null ? '' : String(existing.value);
      });
      setDrafts(nextDrafts);
    } catch {
      setFields([]);
      setValues([]);
    } finally {
      setLoading(false);
    }
  }, [file.folder_id, file.id]);

  useEffect(() => {
    load();
  }, [load]);

  const parseValue = (field: MetadataField, raw: string) => {
    if (raw === '') return null;
    if (field.field_type === 'number') return Number(raw);
    if (field.field_type === 'bool') return raw === 'true';
    return raw;
  };

  const save = async (field: MetadataField) => {
    setSavingFieldId(field.id);
    try {
      await metadataApi.setValue({
        file_id: file.id,
        field_id: field.id,
        value: parseValue(field, drafts[field.id] ?? ''),
      });
      toast.success('Metadata saved');
      await load();
    } catch {
      toast.error('Metadata could not be saved');
    } finally {
      setSavingFieldId(null);
    }
  };

  const clear = async (field: MetadataField) => {
    const existing = valueByField.get(field.id);
    if (!existing) {
      setDrafts((prev) => ({ ...prev, [field.id]: '' }));
      return;
    }
    setSavingFieldId(field.id);
    try {
      await metadataApi.deleteValue(existing.id);
      toast.success('Metadata cleared');
      await load();
    } catch {
      toast.error('Metadata could not be cleared');
    } finally {
      setSavingFieldId(null);
    }
  };

  const renderInput = (field: MetadataField) => {
    const commonStyle = { width: '100%', padding: '6px 8px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 12, boxSizing: 'border-box' as const };
    const value = drafts[field.id] ?? '';
    if (field.field_type === 'bool') {
      return (
        <select value={value} onChange={(event) => setDrafts((prev) => ({ ...prev, [field.id]: event.target.value }))} style={commonStyle}>
          <option value="">Unset</option>
          <option value="true">True</option>
          <option value="false">False</option>
        </select>
      );
    }
    if (field.field_type === 'select' && Array.isArray(field.validation_rules?.options)) {
      return (
        <select value={value} onChange={(event) => setDrafts((prev) => ({ ...prev, [field.id]: event.target.value }))} style={commonStyle}>
          <option value="">Unset</option>
          {(field.validation_rules.options as string[]).map((option) => (
            <option key={option} value={option}>{option}</option>
          ))}
        </select>
      );
    }
    return (
      <input
        value={value}
        type={field.field_type === 'number' ? 'number' : field.field_type === 'date' ? 'date' : 'text'}
        onChange={(event) => setDrafts((prev) => ({ ...prev, [field.id]: event.target.value }))}
        style={commonStyle}
      />
    );
  };

  return (
    <div style={{ borderTop: '1px solid #f1f5f9', paddingTop: 12 }}>
      <div style={{ fontSize: 13, fontWeight: 600, marginBottom: 8 }}>Metadata</div>
      {loading ? (
        <p style={{ color: '#94a3b8' }}>Loading metadata...</p>
      ) : fields.length === 0 ? (
        <p style={{ color: '#94a3b8' }}>No metadata fields configured.</p>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          {fields.map((field) => (
            <div key={field.id} style={{ display: 'grid', gridTemplateColumns: '90px minmax(0, 1fr)', gap: 8, alignItems: 'start' }}>
              <label style={{ color: '#64748b', fontSize: 12, paddingTop: 6 }}>
                {field.name}{field.is_required ? ' *' : ''}
              </label>
              <div>
                {renderInput(field)}
                <div style={{ display: 'flex', gap: 6, marginTop: 6 }}>
                  <button onClick={() => save(field)} disabled={savingFieldId === field.id} style={{ padding: '4px 10px', border: '1px solid #2563eb', borderRadius: 5, background: '#2563eb', color: '#fff', cursor: 'pointer', fontSize: 11 }}>
                    Save
                  </button>
                  <button onClick={() => clear(field)} disabled={savingFieldId === field.id} style={{ padding: '4px 10px', border: '1px solid #d1d5db', borderRadius: 5, background: 'none', cursor: 'pointer', fontSize: 11 }}>
                    Clear
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
