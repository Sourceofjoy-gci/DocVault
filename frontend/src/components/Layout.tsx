import React, { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import SearchBar from './SearchBar';
import NotificationsMenu from './NotificationsMenu';

const navLinks = [
  { to: '/files', label: 'My Files' },
  { to: '/shared', label: 'Shared with Me' },
  { to: '/starred', label: 'Starred' },
  { to: '/trash', label: 'Trash' },
  { to: '/developer', label: 'Developer' },
  { to: '/webhooks', label: 'Webhooks' },
];

const adminLinks = [
  { to: '/admin', label: 'Console' },
  { to: '/admin/groups', label: 'Groups' },
  { to: '/admin/metadata', label: 'Metadata' },
  { to: '/admin/governance', label: 'Governance' },
  { to: '/admin/storage', label: 'Storage' },
  { to: '/admin/indexing', label: 'Indexing' },
  { to: '/admin/security', label: 'Security' },
  { to: '/admin/audit', label: 'Audit' },
  { to: '/admin/data-protection', label: 'Data Protection' },
  { to: '/admin/disposition', label: 'Disposition' },
  { to: '/admin/import-export', label: 'Import / Export' },
  { to: '/admin/devices', label: 'Devices' },
  { to: '/admin/reports', label: 'Reports' },
  { to: '/admin/system', label: 'System Health' },
  { to: '/admin/backups', label: 'Backups' },
];

export default function Layout({ children }: { children: React.ReactNode }) {
  const { user, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  useEffect(() => {
    setMobileNavOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    if (!mobileNavOpen) return;
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setMobileNavOpen(false);
    };
    document.addEventListener('keydown', closeOnEscape);
    return () => document.removeEventListener('keydown', closeOnEscape);
  }, [mobileNavOpen]);

  const isActive = (path: string) => {
    if (path === '/files') return location.pathname === '/files' || location.pathname.startsWith('/files/');
    return location.pathname === path;
  };

  const handleSearch = (q: string) => {
    navigate(`/search?q=${encodeURIComponent(q)}`);
  };

  return (
    <div className="docuvault-shell">
      {mobileNavOpen && (
        <div className="docuvault-nav-backdrop" aria-hidden="true" onClick={() => setMobileNavOpen(false)} />
      )}
      {/* Sidebar */}
      <nav id="primary-navigation" className={`docuvault-sidebar${mobileNavOpen ? ' is-open' : ''}`} aria-label="Primary">
        <div className="docuvault-sidebar-heading">
          <span>DocuVault</span>
          <button type="button" className="docuvault-nav-close" aria-label="Close navigation" onClick={() => setMobileNavOpen(false)}>×</button>
        </div>
        {navLinks.map((l) => (
          <Link
            key={l.to}
            to={l.to}
            onClick={() => setMobileNavOpen(false)}
            style={{
              color: isActive(l.to) ? '#60a5fa' : '#94a3b8',
              textDecoration: 'none',
              padding: '8px 0',
              fontSize: 14,
            }}
          >
            {l.label}
          </Link>
        ))}
        {user?.role === 'admin' && (
          <div className="docuvault-admin-nav" style={{ marginTop: 24, borderTop: '1px solid rgba(148,163,184,0.25)', paddingTop: 12 }}>
            <div style={{ fontSize: 11, color: '#64748b', textTransform: 'uppercase', marginBottom: 6 }}>Admin</div>
            {adminLinks.map((l) => (
              <Link
                key={l.to}
                to={l.to}
                onClick={() => setMobileNavOpen(false)}
                style={{
                  color: isActive(l.to) ? '#60a5fa' : '#94a3b8',
                  textDecoration: 'none',
                  padding: '8px 0',
                  fontSize: 14,
                  display: 'block',
                }}
              >
                {l.label}
              </Link>
            ))}
          </div>
        )}
        <div style={{ marginTop: 'auto' }}>
          <div style={{ fontSize: 12, color: '#94a3b8', marginBottom: 4, overflowWrap: 'anywhere' }}>{user?.email}</div>
          <button
            onClick={logout}
            style={{ background: 'none', border: 'none', color: '#94a3b8', cursor: 'pointer', fontSize: 12, padding: 0 }}
          >
            Logout
          </button>
        </div>
      </nav>
      {/* Main */}
      <main className="docuvault-main">
        {/* Top bar */}
        <header className="docuvault-header">
          <button
            type="button"
            className="docuvault-nav-toggle"
            aria-label="Open navigation"
            aria-controls="primary-navigation"
            aria-expanded={mobileNavOpen}
            onClick={() => setMobileNavOpen(true)}
          >
            ☰
          </button>
          <SearchBar onSearch={handleSearch} style={{ flex: 1, maxWidth: 400 }} />
          <NotificationsMenu />
        </header>
        {/* Content */}
        <div className="docuvault-content">{children}</div>
      </main>
    </div>
  );
}
