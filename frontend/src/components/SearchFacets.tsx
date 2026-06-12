import { useState } from 'react';

export interface FacetFilters {
  type: string[];
  owner: string[];
  datePreset: string;
  dateFrom: string;
  dateTo: string;
  tags: string[];
}

interface SearchFacetsProps {
  filters: FacetFilters;
  onChange: (filters: FacetFilters) => void;
}

const FILE_TYPES = [
  { value: 'image/', label: 'Images' },
  { value: 'application/pdf', label: 'PDFs' },
  { value: 'application/msword', label: 'Word' },
  { value: 'application/vnd.openxmlformats', label: 'Excel' },
  { value: 'text/', label: 'Text' },
];

const DATE_PRESETS = [
  { value: 'today', label: 'Today' },
  { value: 'this_week', label: 'This week' },
  { value: 'this_month', label: 'This month' },
  { value: 'custom', label: 'Custom' },
];

interface FilterChip {
  label: string;
  onRemove: () => void;
}

export default function SearchFacets({ filters, onChange }: SearchFacetsProps) {
  const [showCustomDates, setShowCustomDates] = useState(filters.datePreset === 'custom');

  const toggleType = (val: string) => {
    const next = filters.type.includes(val)
      ? filters.type.filter(t => t !== val)
      : [...filters.type, val];
    onChange({ ...filters, type: next });
  };

  const handleDatePreset = (preset: string) => {
    setShowCustomDates(preset === 'custom');
    onChange({ ...filters, datePreset: preset });
  };

  const handleDateFrom = (v: string) => onChange({ ...filters, dateFrom: v });
  const handleDateTo = (v: string) => onChange({ ...filters, dateTo: v });

  const clearAll = () => {
    onChange({ type: [], owner: [], datePreset: '', dateFrom: '', dateTo: '', tags: [] });
    setShowCustomDates(false);
  };

  const activeChips: FilterChip[] = [
    ...filters.type.map(t => ({ label: FILE_TYPES.find(f => f.value === t)?.label ?? t, onRemove: () => toggleType(t) })),
    ...(filters.datePreset ? [{ label: DATE_PRESETS.find(d => d.value === filters.datePreset)?.label ?? filters.datePreset, onRemove: () => { onChange({ ...filters, datePreset: '' }); setShowCustomDates(false); } }] : []),
    ...(filters.dateFrom ? [{ label: `From ${filters.dateFrom}`, onRemove: () => handleDateFrom('') }] : []),
    ...(filters.dateTo ? [{ label: `To ${filters.dateTo}`, onRemove: () => handleDateTo('') }] : []),
    ...filters.tags.map(t => ({ label: t, onRemove: () => onChange({ ...filters, tags: filters.tags.filter(tag => tag !== t) }) })),
  ];

  return (
    <div style={{ width: 220, flexShrink: 0, fontSize: 13 }}>
      {activeChips.length > 0 && (
        <div style={{ marginBottom: 12 }}>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4, marginBottom: 6 }}>
            {activeChips.map((chip, i) => (
              <span
                key={i}
                style={{ display: 'inline-flex', alignItems: 'center', gap: 4, padding: '2px 8px', background: '#eff6ff', border: '1px solid #bfdbfe', borderRadius: 12, fontSize: 11, color: '#1d4ed8' }}
              >
                {chip.label}
                <span onClick={chip.onRemove} style={{ cursor: 'pointer', fontSize: 14, lineHeight: 1 }}>×</span>
              </span>
            ))}
          </div>
          <button
            onClick={clearAll}
            style={{ background: 'none', border: 'none', color: '#64748b', cursor: 'pointer', fontSize: 11, padding: 0 }}
          >
            Clear all filters
          </button>
        </div>
      )}

      {/* File Type */}
      <div style={{ marginBottom: 20 }}>
        <div style={{ fontWeight: 600, marginBottom: 8, color: '#374151', fontSize: 12, textTransform: 'uppercase', letterSpacing: 0.5 }}>File Type</div>
        {FILE_TYPES.map(ft => (
          <label key={ft.value} style={{ display: 'flex', alignItems: 'center', gap: 6, padding: '3px 0', cursor: 'pointer', color: '#4b5563' }}>
            <input
              type="checkbox"
              checked={filters.type.includes(ft.value)}
              onChange={() => toggleType(ft.value)}
              style={{ cursor: 'pointer' }}
            />
            {ft.label}
          </label>
        ))}
      </div>

      {/* Date Range */}
      <div style={{ marginBottom: 20 }}>
        <div style={{ fontWeight: 600, marginBottom: 8, color: '#374151', fontSize: 12, textTransform: 'uppercase', letterSpacing: 0.5 }}>Date Range</div>
        {DATE_PRESETS.map(dp => (
          <label key={dp.value} style={{ display: 'flex', alignItems: 'center', gap: 6, padding: '3px 0', cursor: 'pointer', color: '#4b5563' }}>
            <input
              type="radio"
              name="datePreset"
              checked={filters.datePreset === dp.value}
              onChange={() => handleDatePreset(dp.value)}
              style={{ cursor: 'pointer' }}
            />
            {dp.label}
          </label>
        ))}
        {showCustomDates && (
          <div style={{ marginTop: 8, paddingLeft: 20 }}>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
              <div>
                <span style={{ fontSize: 11, color: '#94a3b8' }}>From</span>
                <input
                  type="date"
                  value={filters.dateFrom}
                  onChange={e => handleDateFrom(e.target.value)}
                  style={{ width: '100%', fontSize: 12, padding: '2px 4px', border: '1px solid #d1d5db', borderRadius: 4 }}
                />
              </div>
              <div>
                <span style={{ fontSize: 11, color: '#94a3b8' }}>To</span>
                <input
                  type="date"
                  value={filters.dateTo}
                  onChange={e => handleDateTo(e.target.value)}
                  style={{ width: '100%', fontSize: 12, padding: '2px 4px', border: '1px solid #d1d5db', borderRadius: 4 }}
                />
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}