import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import toast from 'react-hot-toast';
import { usersApi } from '../api/client';
import type { AdminUserSummary } from '../types';

const modules = [
  { title: 'Users', path: '/admin', description: 'User counts and role mix.' },
  { title: 'Groups', path: '/admin/groups', description: 'Security groups and membership.' },
  { title: 'Storage', path: '/admin/storage', description: 'Quotas, usage, and capacity.' },
  { title: 'Security', path: '/admin/security', description: 'Malware quarantine and release.' },
  { title: 'Indexing', path: '/admin/indexing', description: 'OCR and indexing jobs.' },
  { title: 'Records', path: '/admin/disposition', description: 'Disposition approval queue.' },
  { title: 'Audit', path: '/admin/audit', description: 'Audit events and export.' },
  { title: 'Reports', path: '/admin/reports', description: 'Usage and governance reporting.' },
  { title: 'System Health', path: '/admin/system', description: 'Service and worker status.' },
  { title: 'Backups', path: '/admin/backups', description: 'Backup manifests and restore dry runs.' },
];

export default function AdminDashboard() {
  const [summary, setSummary] = useState<AdminUserSummary | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    setLoading(true);
    usersApi.adminSummary()
      .then((response) => setSummary(response.data))
      .catch(() => {
        setSummary(null);
        toast.error('Admin summary could not be loaded');
      })
      .finally(() => setLoading(false));
  }, []);

  const metrics = [
    ['Total users', summary?.total ?? 0],
    ['Active', summary?.active ?? 0],
    ['Admins', summary?.admins ?? 0],
    ['Editors', summary?.editors ?? 0],
    ['Viewers', summary?.viewers ?? 0],
  ];

  return (
    <div>
      <div style={{ marginBottom: 18 }}>
        <h1 style={{ margin: 0, fontSize: 24 }}>Admin Console</h1>
        <p style={{ margin: '4px 0 0', color: '#64748b', fontSize: 13 }}>Operations, governance, security, and reporting modules.</p>
      </div>

      <section style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))', gap: 10, marginBottom: 18 }}>
        {metrics.map(([label, value]) => (
          <div key={label} style={{ border: '1px solid #e5e7eb', borderRadius: 8, padding: 14, background: '#fff' }}>
            <div style={{ color: '#64748b', fontSize: 12 }}>{label}</div>
            <div style={{ fontSize: 24, fontWeight: 700, marginTop: 4 }}>{loading ? '-' : value}</div>
          </div>
        ))}
      </section>

      <section style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 10 }}>
        {modules.map((module) => (
          <Link
            key={module.title}
            to={module.path}
            style={{ textDecoration: 'none', color: 'inherit', border: '1px solid #e5e7eb', borderRadius: 8, padding: 14, background: '#fff', minHeight: 82 }}
          >
            <div style={{ fontSize: 15, fontWeight: 700, marginBottom: 6 }}>{module.title}</div>
            <div style={{ color: '#64748b', fontSize: 12, lineHeight: 1.45 }}>{module.description}</div>
          </Link>
        ))}
      </section>
    </div>
  );
}
