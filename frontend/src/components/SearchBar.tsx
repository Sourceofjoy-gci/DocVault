import { useState, useRef, useEffect, useCallback } from 'react';
import type { CSSProperties } from 'react';
import { useNavigate } from 'react-router-dom';
import { Clock, Search, X } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { cn } from '@/lib/utils';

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
  const prev = getRecentSearches().filter((s) => s !== q);
  const next = [q, ...prev].slice(0, MAX_RECENT);
  localStorage.setItem(RECENT_SEARCHES_KEY, JSON.stringify(next));
}

function clearRecentSearches() {
  localStorage.removeItem(RECENT_SEARCHES_KEY);
}

interface SearchBarProps {
  initialValue?: string;
  onSearch?: (q: string) => void;
  style?: CSSProperties;
  className?: string;
}

export default function SearchBar({ initialValue = '', onSearch, style, className }: SearchBarProps) {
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

  const handleChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    const q = event.target.value;
    setValue(q);
    if (debounceRef.current) clearTimeout(debounceRef.current);
    if (q.trim().length >= 2) {
      debounceRef.current = setTimeout(() => {
        doSearch(q);
      }, 300);
    }
  };

  const handleKeyDown = (event: React.KeyboardEvent) => {
    if (event.key === 'Enter') {
      if (debounceRef.current) clearTimeout(debounceRef.current);
      doSearch(value);
    }
    if (event.key === 'Escape') {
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
    const handler = (event: MouseEvent) => {
      const target = event.target as Element;
      if (!target.closest('.search-bar-container')) setOpen(false);
    };
    document.addEventListener('mousedown', handler);
    return () => document.removeEventListener('mousedown', handler);
  }, []);

  return (
    <div className={cn('search-bar-container relative w-full', className)} style={style}>
      <div className="relative flex items-center">
        <Search className="pointer-events-none absolute left-3 size-4 text-muted-foreground" aria-hidden="true" />
        <Input
          ref={inputRef}
          type="search"
          value={value}
          onChange={handleChange}
          onKeyDown={handleKeyDown}
          onFocus={() => setOpen(true)}
          placeholder="Search DocuVault..."
          className="h-9 pl-9 pr-9"
        />
        {value ? (
          <Button
            type="button"
            variant="ghost"
            size="icon-xs"
            onClick={handleClear}
            className="absolute right-1 top-1/2 -translate-y-1/2"
            aria-label="Clear search"
          >
            <X />
          </Button>
        ) : null}
      </div>

      {open && recent.length > 0 ? (
        <div className="absolute left-0 right-0 top-full z-40 mt-2 overflow-hidden rounded-lg bg-popover text-popover-foreground shadow-lg ring-1 ring-foreground/10">
          <div className="px-3 py-2 text-xs font-medium uppercase tracking-wide text-muted-foreground">
            Recent searches
          </div>
          {recent.map((q) => (
            <div key={q} className="flex items-center gap-1 px-2 py-1 hover:bg-muted focus-within:bg-muted">
              <button
                type="button"
                onClick={() => handleRecentClick(q)}
                className="flex min-w-0 flex-1 items-center gap-2 rounded-md px-1 py-1 text-left text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <Clock className="size-3.5 shrink-0 text-muted-foreground" aria-hidden="true" />
                <span className="min-w-0 flex-1 truncate">{q}</span>
              </button>
              <Button
                type="button"
                variant="ghost"
                size="icon-xs"
                onClick={() => {
                  const updated = recent.filter((item) => item !== q);
                  localStorage.setItem(RECENT_SEARCHES_KEY, JSON.stringify(updated));
                  setRecent(updated);
                }}
                aria-label={`Remove ${q} from recent searches`}
              >
                <X />
              </Button>
            </div>
          ))}
          <div className="border-t px-3 py-2">
            <Button
              type="button"
              variant="ghost"
              size="xs"
              onClick={() => {
                clearRecentSearches();
                setRecent([]);
              }}
              className="h-6 px-1"
            >
              Clear recent searches
            </Button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
