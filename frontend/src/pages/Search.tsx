import { useState, useEffect } from 'react';
import { useSearchParams } from 'react-router-dom';
import { searchApi } from '../api/client';
import type { SearchParams as ApiSearchParams } from '../api/client';
import type { FileRecord } from '../types';
import SearchFacets from '../components/SearchFacets';
import type { FacetFilters } from '../components/SearchFacets';
import PreviewPane from '../components/PreviewPane';
import AdvancedSearchDialog from '../components/AdvancedSearchDialog';

const defaultFilters: FacetFilters = {
  type: [],
  owner: [],
  datePreset: '',
  dateFrom: '',
  dateTo: '',
  tags: [],
};

export default function Search() {
  const [params] = useSearchParams();
  const query = params.get('q') || '';
  const [results, setResults] = useState<FileRecord[]>([]);
  const [total, setTotal] = useState(0);
  const [totalIsExact, setTotalIsExact] = useState(true);
  const [loading, setLoading] = useState(false);
  const [filters, setFilters] = useState<FacetFilters>(defaultFilters);
  const [advancedFilters, setAdvancedFilters] = useState<ApiSearchParams>({});
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [sort, setSort] = useState('relevance');
  const [previewFile, setPreviewFile] = useState<FileRecord | null>(null);

  useEffect(() => {
    const effectiveQuery = advancedFilters.q ?? query;
    if (!effectiveQuery) return;
    setLoading(true);

    const apiFilters: ApiSearchParams = { ...advancedFilters, q: effectiveQuery, sort };
    if (filters.type.length) apiFilters.type = filters.type.join(',');
    if (filters.dateFrom) apiFilters.date_from = filters.dateFrom;
    if (filters.dateTo) apiFilters.date_to = filters.dateTo;

    searchApi.search(apiFilters)
      .then((res) => {
        setResults(res.data.items || []);
        setTotal(res.data.total || 0);
        setTotalIsExact(res.data.total_is_exact !== false);
      })
      .catch(() => setResults([]))
      .finally(() => setLoading(false));
  }, [query, filters, advancedFilters, sort]);

  const formatSize = (bytes: number) => {
    if (!bytes) return 'Unknown';
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
  };

  const getFileIcon = (file: FileRecord) => {
    if (file.mime_type?.startsWith('image/')) return '🖼';
    if (file.mime_type === 'application/pdf') return '📕';
    if (file.mime_type === 'folder') return '📁';
    return '📄';
  };

  return (
    <div style={{ display: 'flex', gap: 24, height: '100%' }}>
      {/* Facets sidebar */}
      <SearchFacets filters={filters} onChange={setFilters} />

      {/* Main results */}
      <div style={{ flex: 1, overflow: 'auto' }}>
        <div style={{ marginBottom: 16 }}>
          <h2 style={{ marginBottom: 8 }}>
            {total > 0
              ? <>{totalIsExact ? '' : 'At least '}{total} result{total !== 1 ? 's' : ''} for &ldquo;{query}&rdquo;</>
              : <>Search results for &ldquo;{query}&rdquo;</>
            }
          </h2>
          <div style={{ display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap' }}>
            <label style={{ fontSize: 12, color: '#64748b' }}>
              Sort:
              <select
                value={sort}
                onChange={(e) => setSort(e.target.value)}
                style={{ marginLeft: 6, fontSize: 12, padding: '2px 6px', border: '1px solid #d1d5db', borderRadius: 4 }}
              >
                <option value="relevance">Relevance</option>
                <option value="name">Name</option>
                <option value="size">Size</option>
                <option value="modified">Modified</option>
              </select>
            </label>
            <button
              onClick={() => setShowAdvanced(true)}
              style={{ padding: '4px 10px', border: '1px solid #d1d5db', borderRadius: 4, background: '#fff', cursor: 'pointer', fontSize: 12 }}
            >
              Advanced
            </button>
          </div>
        </div>

        {loading ? (
          <p style={{ color: '#94a3b8' }}>Searching...</p>
        ) : !totalIsExact && results.length === 0 ? (
          <p style={{ color: '#94a3b8' }}>
            No accessible results were found in the first 1,000 matches. Refine your search to continue.
          </p>
        ) : results.length === 0 ? (
          <p style={{ color: '#94a3b8' }}>
            {query ? `No results found for "${query}".` : 'Enter a search term above.'}
          </p>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
            {results.map((file) => (
              <div
                key={file.id}
                onClick={() => setPreviewFile(file)}
                style={{
                  display: 'flex', alignItems: 'center', gap: 12,
                  padding: '10px 12px', borderBottom: '1px solid #f1f5f9',
                  cursor: 'pointer',
                }}
                onMouseEnter={(e) => (e.currentTarget.style.background = '#f8fafc')}
                onMouseLeave={(e) => (e.currentTarget.style.background = 'transparent')}
              >
                <span style={{ fontSize: 20 }}>{getFileIcon(file)}</span>
                <div style={{ flex: 1 }}>
                  <div style={{ fontSize: 13, fontWeight: 500 }}>{file.name}</div>
                  <div style={{ fontSize: 11, color: '#94a3b8' }}>
                    {file.mime_type !== 'folder' && formatSize(file.size_bytes)}
                    {file.updated_at && ` · Modified ${new Date(file.updated_at).toLocaleDateString()}`}
                  </div>
                </div>
                <button
                  onClick={(e) => { e.stopPropagation(); setPreviewFile(file); }}
                  style={{ padding: '4px 10px', border: '1px solid #d1d5db', borderRadius: 4, background: 'none', cursor: 'pointer', fontSize: 11 }}
                >
                  Open
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Preview pane */}
      {previewFile && (
        <PreviewPane
          file={previewFile}
          onClose={() => setPreviewFile(null)}
        />
      )}

      <AdvancedSearchDialog
        isOpen={showAdvanced}
        query={query}
        filters={{ ...advancedFilters, sort }}
        onClose={() => setShowAdvanced(false)}
        onApply={(nextFilters) => {
          setAdvancedFilters(nextFilters);
          if (nextFilters.sort) setSort(nextFilters.sort);
        }}
      />
    </div>
  );
}
