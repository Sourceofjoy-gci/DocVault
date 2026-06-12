import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { apiTokensApi } from '../api/client';
import type { ApiToken } from '../types';

function formatDate(value: string | null) {
  if (!value) return '-';
  return new Date(value).toLocaleString();
}

export default function DeveloperSettings() {
  const [tokens, setTokens] = useState<ApiToken[]>([]);
  const [name, setName] = useState('');
  const [scopes, setScopes] = useState('files:read,tokens:read');
  const [newToken, setNewToken] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const response = await apiTokensApi.list();
      setTokens(response.data || []);
    } catch {
      setTokens([]);
      toast.error('API tokens could not be loaded');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const createToken = async () => {
    const trimmedName = name.trim();
    if (!trimmedName) return;
    try {
      const parsedScopes = scopes.split(',').map((scope) => scope.trim()).filter(Boolean);
      const response = await apiTokensApi.create({ name: trimmedName, scopes: parsedScopes });
      setNewToken(response.data.token);
      setName('');
      toast.success('API token created');
      await load();
    } catch {
      toast.error('API token could not be created');
    }
  };

  const revoke = async (token: ApiToken) => {
    if (!window.confirm(`Revoke "${token.name}"?`)) return;
    try {
      await apiTokensApi.revoke(token.id);
      toast.success('API token revoked');
      await load();
    } catch {
      toast.error('API token could not be revoked');
    }
  };

  return (
    <div>
      <div style={{ marginBottom: 16 }}>
        <h1 style={{ margin: 0, fontSize: 24 }}>Developer Settings</h1>
        <p style={{ margin: '4px 0 0', color: '#64748b', fontSize: 13 }}>Scoped API access tokens for integrations and automation.</p>
      </div>

      {newToken && (
        <section style={{ border: '1px solid #bfdbfe', borderRadius: 8, background: '#eff6ff', padding: 14, marginBottom: 16 }}>
          <div style={{ fontWeight: 700, marginBottom: 6 }}>New token</div>
          <div style={{ color: '#1e3a8a', fontSize: 12, wordBreak: 'break-all' }}>{newToken}</div>
        </section>
      )}

      <section style={{ border: '1px solid #e5e7eb', borderRadius: 8, background: '#fff', padding: 14, marginBottom: 16 }}>
        <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) minmax(0, 1fr) 120px', gap: 8, alignItems: 'center' }}>
          <input value={name} onChange={(event) => setName(event.target.value)} placeholder="Token name" style={{ padding: '8px 10px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 13 }} />
          <input value={scopes} onChange={(event) => setScopes(event.target.value)} placeholder="scopes" style={{ padding: '8px 10px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 13 }} />
          <button onClick={createToken} style={{ padding: '8px 12px', border: 'none', borderRadius: 6, background: '#2563eb', color: '#fff', cursor: 'pointer', fontSize: 13 }}>
            Create
          </button>
        </div>
      </section>

      <section style={{ border: '1px solid #e5e7eb', borderRadius: 8, background: '#fff', overflow: 'hidden' }}>
        {loading ? (
          <p style={{ padding: 14, color: '#94a3b8' }}>Loading tokens...</p>
        ) : tokens.length === 0 ? (
          <p style={{ padding: 14, color: '#94a3b8' }}>No API tokens created.</p>
        ) : (
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
            <thead>
              <tr style={{ textAlign: 'left', color: '#64748b', borderBottom: '1px solid #f1f5f9' }}>
                <th style={{ padding: 12 }}>Name</th>
                <th style={{ padding: 12 }}>Scopes</th>
                <th style={{ padding: 12 }}>Last used</th>
                <th style={{ padding: 12 }}>Status</th>
                <th style={{ padding: 12, width: 100 }}>Action</th>
              </tr>
            </thead>
            <tbody>
              {tokens.map((token) => (
                <tr key={token.id} style={{ borderBottom: '1px solid #f8fafc' }}>
                  <td style={{ padding: 12 }}>
                    <div style={{ fontWeight: 600 }}>{token.name}</div>
                    <div style={{ color: '#94a3b8', fontSize: 11 }}>{token.token_prefix}</div>
                  </td>
                  <td style={{ padding: 12 }}>{token.scopes.join(', ') || '-'}</td>
                  <td style={{ padding: 12 }}>{formatDate(token.last_used_at)}</td>
                  <td style={{ padding: 12 }}>{token.revoked_at ? 'revoked' : 'active'}</td>
                  <td style={{ padding: 12 }}>
                    <button onClick={() => revoke(token)} disabled={Boolean(token.revoked_at)} style={{ padding: '5px 9px', border: '1px solid #dc2626', borderRadius: 5, background: token.revoked_at ? '#f8fafc' : '#dc2626', color: token.revoked_at ? '#94a3b8' : '#fff', cursor: token.revoked_at ? 'default' : 'pointer', fontSize: 12 }}>
                      Revoke
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}
