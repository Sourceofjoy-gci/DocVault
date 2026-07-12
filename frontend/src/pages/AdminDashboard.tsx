import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import toast from 'react-hot-toast';
import type { LucideIcon } from 'lucide-react';
import {
  Activity,
  ArchiveRestore,
  ArrowRight,
  BarChart3,
  Database,
  FileClock,
  HardDrive,
  Layers,
  Server,
  ShieldCheck,
  UserCog,
  Users,
} from 'lucide-react';
import { usersApi } from '../api/client';
import type { AdminUserSummary } from '../types';
import { Badge } from '@/components/ui/badge';
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card';
import { Skeleton } from '@/components/ui/skeleton';

interface AdminModule {
  title: string;
  path: string;
  description: string;
  icon: LucideIcon;
  label: string;
}

const numberFormatter = new Intl.NumberFormat();

const modules: AdminModule[] = [
  { title: 'Users', path: '/admin/users', description: 'Accounts, status, and RBAC role assignments.', icon: Users, label: 'Identity' },
  { title: 'Groups', path: '/admin/groups', description: 'Security groups and membership.', icon: UserCog, label: 'Access' },
  { title: 'Storage', path: '/admin/storage', description: 'Quotas, usage, and capacity.', icon: HardDrive, label: 'Capacity' },
  { title: 'Security', path: '/admin/security', description: 'Malware quarantine and release.', icon: ShieldCheck, label: 'Protection' },
  { title: 'Indexing', path: '/admin/indexing', description: 'OCR and indexing jobs.', icon: Layers, label: 'Search' },
  { title: 'Records', path: '/admin/disposition', description: 'Disposition approval queue.', icon: FileClock, label: 'Retention' },
  { title: 'Audit', path: '/admin/audit', description: 'Audit events and export.', icon: Activity, label: 'Traceability' },
  { title: 'Reports', path: '/admin/reports', description: 'Usage and governance reporting.', icon: BarChart3, label: 'Insights' },
  { title: 'System Health', path: '/admin/system', description: 'Service and worker status.', icon: Server, label: 'Operations' },
  { title: 'Backups', path: '/admin/backups', description: 'Backup manifests and restore dry runs.', icon: ArchiveRestore, label: 'Resilience' },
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

  const metrics = useMemo(
    () => [
      { label: 'Total users', value: summary?.total ?? 0, icon: Users },
      { label: 'Active', value: summary?.active ?? 0, icon: ShieldCheck },
      { label: 'Inactive', value: summary?.inactive ?? 0, icon: Activity },
      { label: 'Admins', value: summary?.admins ?? 0, icon: UserCog },
      { label: 'Editors', value: summary?.editors ?? 0, icon: Database },
      { label: 'Viewers', value: summary?.viewers ?? 0, icon: BarChart3 },
    ],
    [summary]
  );

  return (
    <div className="space-y-6">
      <header className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div className="min-w-0">
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <Badge variant="secondary">Admin console</Badge>
            <Badge variant="outline">Governance</Badge>
          </div>
          <h1 className="font-heading text-2xl font-semibold tracking-normal sm:text-3xl">Administration</h1>
          <p className="mt-2 max-w-2xl text-sm text-muted-foreground">
            Manage users, security, retention, storage, reporting, and system operations from one workspace.
          </p>
        </div>
      </header>

      <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6" aria-label="User administration summary">
        {metrics.map((metric) => {
          const Icon = metric.icon;

          return (
            <Card key={metric.label} size="sm">
              <CardHeader>
                <CardTitle className="text-sm">{metric.label}</CardTitle>
                <CardAction>
                  <Icon className="size-4 text-muted-foreground" aria-hidden="true" />
                </CardAction>
              </CardHeader>
              <CardContent>
                {loading ? (
                  <Skeleton className="h-8 w-16" />
                ) : (
                  <div className="text-2xl font-semibold tabular-nums">{numberFormatter.format(metric.value)}</div>
                )}
              </CardContent>
            </Card>
          );
        })}
      </section>

      <section className="space-y-3" aria-labelledby="admin-modules-heading">
        <div className="flex items-center justify-between gap-3">
          <div>
            <h2 id="admin-modules-heading" className="font-heading text-lg font-semibold">
              Modules
            </h2>
            <p className="text-sm text-muted-foreground">Common administration areas are grouped by operational purpose.</p>
          </div>
        </div>

        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {modules.map((module) => {
            const Icon = module.icon;

            return (
              <Link
                key={module.title}
                to={module.path}
                className="group rounded-xl outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
                aria-label={`Open ${module.title}`}
              >
                <Card className="h-full transition-colors group-hover:bg-muted/40">
                  <CardHeader>
                    <CardTitle className="flex items-center gap-2">
                      <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-muted">
                        <Icon className="size-4 text-muted-foreground" aria-hidden="true" />
                      </span>
                      {module.title}
                    </CardTitle>
                    <CardAction>
                      <Badge variant="outline">{module.label}</Badge>
                    </CardAction>
                    <CardDescription>{module.description}</CardDescription>
                  </CardHeader>
                  <CardContent className="flex items-center text-sm font-medium text-primary">
                    Open module
                    <ArrowRight className="ml-1 size-4 transition-transform group-hover:translate-x-0.5" aria-hidden="true" />
                  </CardContent>
                </Card>
              </Link>
            );
          })}
        </div>
      </section>
    </div>
  );
}
