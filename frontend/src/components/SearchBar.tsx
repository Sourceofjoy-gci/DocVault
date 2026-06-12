import { useState, useRef, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';

const RECENT_SEARCHES_KEY = 'dv_recent_searches';
const MAX_RECENT = 5;

function getRecentSearches(): string[] {
  try {
    return JSON.parse(localStorage.getItem(RECENT_SEARCHES_KEY) || '[]');
  } catch {
    return [];
  }
}

function saveRecentSearch(q: string) {
  const prev = getRecentSearches().filter(s => s !== q);
  const next = [q, ...prev].slice(0, MAX_RECENT);
  localStorage.setItem(RECENT_SEARCHES_KEY, JSON.stringify(next));
}

function clearRecentSearches() {
  localStorage.removeItem(RECENT_SEARCHES_KEY);
}

interface SearchBarProps {
  initialValue?: string;
  onSearch?: (q: string) => void;
  style?: React.CSSProperties;
}

export default function SearchBar({ initialValue = '', onSearch, style }: SearchBarProps) {
  const [value, setValue] = useState(initialValue);
  const [open, setOpen] = useState(false);
  const [recent, setRecent] = useState<string[]>(getRecentSearches);
  const inputRef = useRef<HTMLInputElement>(null);
  const debounceRef = useRef<ReturnType<typeof setTimeout>>();
  const navigate = useNavigate();

  useEffect(() => {
    setValue(initialValue);
  }, [initialValue]);

  const doSearch = useCallback((q: string) => {
    const trimmed = q.trim();
    if (!trimmed) return;
    saveRecentSearch(trimmed);
    setRecent(getRecentSearches());
    setOpen(false);
    if (onSearch) {
      onSearch(trimmed);
    } else {
      navigate(`/search?q=${encodeURIComponent(trimmed)}`);
    }
  }, [navigate, onSearch]);

  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const q = e.target.value;
    setValue(q);
    if (debounceRef.current) clearTimeout(debounceRef.current);
    if (q.trim().length >= 2) {
      debounceRef.current = setTimeout(() => {
        doSearch(q);
      }, 300);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter') {
      if (debounceRef.current) clearTimeout(debounceRef.current);
      doSearch(value);
    }
    if (e.key === 'Escape') {
      setOpen(false);
      inputRef.current?.blur();
    }
  };

  const handleClear = () => {
    setValue('');
    if (debounceRef.current) clearTimeout(debounceRef.current);
    inputRef.current?.focus();
  };

  const handleRecentClick = (q: string) => {
    setValue(q);
    doSearch(q);
  };

  useEffect(() => {
    const handler = (e: MouseEvent) => {
      const target = e.target as Element;
      if (!target.closest('.search-bar-container')) setOpen(false);
    };
    document.addEventListener('mousedown', handler);
    return () => document.removeEventListener('mousedown', handler);
  }, []);

  return (
    <div className="search-bar-container" style={{ position: 'relative', ...style }}>
      <div style={{ position: 'relative', display: 'flex', alignItems: 'center' }}>
        <svg
          style={{ position: 'absolute', left: 10, width: 14, height: 14, color: '#94a3b8', pointerEvents: 'none' }}
          fill="none" stroke="currentColor" viewBox="0 0 24 24"
        >
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
        </svg>
        <input
          ref={inputRef}
          type="search"
          value={value}
          onChange={handleChange}
          onKeyDown={handleKeyDown}
          onFocus={() => setOpen(true)}
          placeholder="Search DocuVault..."
          style={{
            width: '100%',
            padding: '6px 32px 6px 32px',
            border: '1px solid #d1d5db',
            borderRadius: 6,
            fontSize: 13,
            outline: 'none',
            background: '#fff',
          }}
        />
        {value && (
          <button
            onClick={handleClear}
            style={{
              position: 'absolute', right: 8, background: 'none', border: 'none',
              cursor: 'pointer', padding: 2, color: '#94a3b8', fontSize: 16, lineHeight: 1,
            }}
            aria-label="Clear search"
          >
            ×
          </button>
        )}
      </div>

      {open && recent.length > 0 && (
        <div
          style={{
            position: 'absolute', top: '100%', left: 0, right: 0, marginTop: 4,
            background: '#fff', border: '1px solid #e5e7eb', borderRadius: 6,
            boxShadow: '0 4px 12px rgba(0,0,0,0.08)', zIndex: 1000, fontSize: 13,
          }}
        >
          <div style={{ padding: '6px 12px 4px', color: '#94a3b8', fontSize: 11, fontWeight: 600, textTransform: 'uppercase' }}>
            Recent Searches
          </div>
          {recent.map((q) => (
            <div
              key={q}
              onClick={() => handleRecentClick(q)}
              style={{ padding: '6px 12px', cursor: 'pointer', display: 'flex', alignItems: 'center', gap: 8 }}
              onMouseEnter={(e) => (e.currentTarget.style.background = '#f8fafc')}
              onMouseLeave={(e) => (e.currentTarget.style.background = 'transparent')}
            >
              <svg style={{ width: 12, height: 12, color: '#94a3b8' }} fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
              <span style={{ flex: 1 }}>{q}</span>
              <span
                onClick={(e) => {
                  e.stopPropagation();
                  const updated = recent.filter(r => r !== q);
                  localStorage.setItem(RECENT_SEARCHES_KEY, JSON.stringify(updated));
                  setRecent(updated);
                }}
                style={{ color: '#94a3b8', fontSize: 14, cursor: 'pointer', padding: '0 2px' }}
              >
                ×
              </span>
            </div>
          ))}
          <div
            style={{ padding: '4px 12px 6px', borderTop: '1px solid #f1f5f9' }}
          >
            <button
              onClick={() => { clearRecentSearches(); setRecent([]); }}
              style={{ background: 'none', border: 'none', color: '#94a3b8', cursor: 'pointer', fontSize: 11, padding: 0 }}
            >
              Clear recent searches
            </button>
          </div>
        </div>
      )}
    </div>
  );
}