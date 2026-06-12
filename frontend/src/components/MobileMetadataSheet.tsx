import { useEffect, useMemo, useState } from 'react';
import type { MetadataField } from '../types';

interface MobileMetadataSheetProps {
  open: boolean;
  files: File[];
  fields: MetadataField[];
  onClose: () => void;
  onSubmit: (values: Record<string, unknown>) => void;
}

const inputStyle = {
  width: '100%',
  boxSizing: 'border-box' as const,
  border: '1px solid #d1d5db',
  borderRadius: 6,
  padding: '9px 10px',
  fontSize: 14,
};

export default function MobileMetadataSheet({ open, files, fields, onClose, onSubmit }: MobileMetadataSheetProps) {
  const requiredFields = useMemo(() => fields.filter((field) => field.is_required), [fields]);
  const [drafts, setDrafts] = useState<Record<string, string>>({});

  useEffect(() => {
    if (!open) return;
    const next: Record<string, string> = {};
    requiredFields.forEach((field) => {
      next[field.id] = '';
    });
    setDrafts(next);
  }, [open, requiredFields]);

  if (!open) return null;

  const parseValue = (field: MetadataField, raw: string) => {
    if (field.field_type === 'number') return Number(raw);
    if (field.field_type === 'bool') return raw === 'true';
    return raw;
  };

  const missingRequired = requiredFields.some((field) => {
    const value = drafts[field.id];
    return value == null || value === '';
  });

  const renderInput = (field: MetadataField) => {
    const value = drafts[field.id] ?? '';
    if (field.field_type === 'bool') {
      return (
        <select value={value} onChange={(event) => setDrafts((prev) => ({ ...prev, [field.id]: event.target.value }))} style={inputStyle}>
          <option value="">Unset</option>
          <option value="true">True</option>
          <option value="false">False</option>
        </select>
      );
    }
    if (field.field_type === 'select' && Array.isArray(field.validation_rules?.options)) {
      return (
        <select value={value} onChange={(event) => setDrafts((prev) => ({ ...prev, [field.id]: event.target.value }))} style={inputStyle}>
          <option value="">Choose</option>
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
        style={inputStyle}
      />
    );
  };

  const submit = () => {
    const values: Record<string, unknown> = {};
    requiredFields.forEach((field) => {
      values[field.id] = parseValue(field, drafts[field.id] ?? '');
    });
    onSubmit(values);
  };

  return (
    <div className="docuvault-sheet-backdrop" onClick={(event) => event.target === event.currentTarget && onClose()}>
      <section className="docuvault-mobile-sheet" aria-modal="true" role="dialog" aria-labelledby="mobile-metadata-title">
        <div style={{ display: 'flex', alignItems: 'start', justifyContent: 'space-between', gap: 12, padding: '16px 18px', borderBottom: '1px solid #e5e7eb' }}>
          <div style={{ minWidth: 0 }}>
            <h2 id="mobile-metadata-title" style={{ margin: 0, fontSize: 16, color: '#0f172a' }}>Required metadata</h2>
            <div style={{ marginTop: 4, color: '#64748b', fontSize: 12, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
              {files.length === 1 ? files[0].name : `${files.length} files`}
            </div>
          </div>
          <button onClick={onClose} aria-label="Close metadata" style={{ border: 'none', background: 'none', color: '#64748b', cursor: 'pointer', fontSize: 20, lineHeight: 1 }}>
            x
          </button>
        </div>
        <div style={{ padding: 18, display: 'grid', gap: 12, overflow: 'auto' }}>
          {requiredFields.map((field) => (
            <label key={field.id} style={{ display: 'grid', gap: 6 }}>
              <span style={{ color: '#334155', fontSize: 13, fontWeight: 600 }}>{field.name}</span>
              {renderInput(field)}
            </label>
          ))}
        </div>
        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, padding: 18, borderTop: '1px solid #e5e7eb' }}>
          <button onClick={onClose} style={{ border: '1px solid #d1d5db', borderRadius: 6, background: '#fff', padding: '8px 12px', cursor: 'pointer', fontSize: 13 }}>
            Cancel
          </button>
          <button
            onClick={submit}
            disabled={missingRequired}
            style={{
              border: 'none',
              borderRadius: 6,
              background: missingRequired ? '#93c5fd' : '#2563eb',
              color: '#fff',
              padding: '8px 12px',
              cursor: missingRequired ? 'not-allowed' : 'pointer',
              fontSize: 13,
            }}
          >
            Continue upload
          </button>
        </div>
      </section>
    </div>
  );
}
