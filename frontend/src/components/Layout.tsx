import type { ReactNode } from 'react';
import { useMemo, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import type { LucideIcon } from 'lucide-react';
import {
  Archive,
  ArchiveRestore,
  BarChart3,
  BookOpenCheck,
  Building2,
  ChevronDown,
  Database,
  FileClock,
  FileText,
  FolderOpen,
  HardDrive,
  KeyRound,
  Layers,
  LogOut,
  Menu,
  Scale,
  Server,
  Settings,
  ShieldCheck,
  Star,
  Trash2,
  UploadCloud,
  UserRound,
  Users,
  Webhook,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import type { User } from '../types';
import JudiciaryLogo from './home/JudiciaryLogo';
import SearchBar from './SearchBar';
import NotificationsMenu from './NotificationsMenu';
import { Avatar, AvatarFallback } from '@/components/ui/avatar';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
import { Separator } from '@/components/ui/separator';
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from '@/components/ui/sheet';
import { cn } from '@/lib/utils';

interface NavigationLink {
  to: string;
  label: string;
  permissions?: string[];
  icon: LucideIcon;
}

const navLinks: NavigationLink[] = [
  { to: '/files', label: 'My Files', icon: FolderOpen },
  { to: '/shared', label: 'Shared with Me', icon: Users },
  { to: '/starred', label: 'Starred', icon: Star },
  {
    to: '/estate-capture',
    label: 'Estate Capture',
    icon: UploadCloud,
    permissions: ['file.create', 'file.edit.draft', 'file.edit.returned'],
  },
  { to: '/estate-reports', label: 'Estate Reports', icon: BarChart3, permissions: ['reports.view'] },
  { to: '/trash', label: 'Trash', icon: Trash2 },
  { to: '/developer', label: 'Developer', icon: KeyRound, permissions: ['settings.manage'] },
  { to: '/webhooks', label: 'Webhooks', icon: Webhook, permissions: ['settings.manage'] },
];

const adminLinks: NavigationLink[] = [
  {
    to: '/admin',
    label: 'Console',
    icon: Building2,
    permissions: ['users.view', 'settings.manage', 'audit.view', 'reports.access_control'],
  },
  { to: '/admin/users', label: 'Users', icon: UserRound, permissions: ['users.view'] },
  { to: '/admin/groups', label: 'Groups', icon: Users, permissions: ['roles.assign'] },
  { to: '/admin/metadata', label: 'Metadata', icon: Database, permissions: ['settings.manage'] },
  { to: '/admin/governance', label: 'Governance', icon: Scale, permissions: ['settings.manage'] },
  { to: '/admin/storage', label: 'Storage', icon: HardDrive, permissions: ['settings.manage'] },
  { to: '/admin/indexing', label: 'Indexing', icon: Layers, permissions: ['settings.manage'] },
  { to: '/admin/security', label: 'Security', icon: ShieldCheck, permissions: ['settings.manage'] },
  { to: '/admin/audit', label: 'Audit', icon: FileText, permissions: ['audit.view'] },
  { to: '/admin/data-protection', label: 'Data Protection', icon: Archive, permissions: ['settings.manage'] },
  { to: '/admin/disposition', label: 'Disposition', icon: BookOpenCheck, permissions: ['settings.manage'] },
  { to: '/admin/import-export', label: 'Import / Export', icon: ArchiveRestore, permissions: ['settings.manage'] },
  { to: '/admin/devices', label: 'Devices', icon: Server, permissions: ['settings.manage'] },
  { to: '/admin/reports', label: 'Reports', icon: BarChart3, permissions: ['reports.access_control'] },
  { to: '/admin/system', label: 'System Health', icon: Settings, permissions: ['settings.manage'] },
  { to: '/admin/backups', label: 'Backups', icon: FileClock, permissions: ['settings.manage'] },
];

function isActivePath(pathname: string, path: string) {
  if (path === '/files') return pathname === '/files' || pathname.startsWith('/files/');
  return pathname === path;
}

function getUserInitials(user: User | null) {
  const source = user?.display_name || user?.email || 'User';
  const words = source.split(/[ @._-]+/).filter(Boolean);
  return words.slice(0, 2).map((word) => word[0]?.toUpperCase()).join('') || 'U';
}

function getUserRoleLabel(user: User | null) {
  if (!user) return 'Signed in';
  if (user.roles?.length) return user.roles.join(', ');
  return user.role.charAt(0).toUpperCase() + user.role.slice(1);
}

function BrandBlock({ compact = false }: { compact?: boolean }) {
  return (
    <div className={cn('flex min-w-0 items-center gap-3', compact && 'gap-2')}>
      <JudiciaryLogo className={cn('shrink-0 rounded-full border bg-background object-contain', compact ? 'size-10' : 'size-12')} />
      <div className="min-w-0">
        <div className={cn('truncate font-heading font-semibold leading-none', compact ? 'text-base' : 'text-lg')}>
          DocuVault
        </div>
        <div className="mt-1 truncate text-xs text-muted-foreground">Judiciary of Eswatini</div>
      </div>
    </div>
  );
}

function NavigationSection({
  title,
  links,
  pathname,
  onNavigate,
}: {
  title: string;
  links: NavigationLink[];
  pathname: string;
  onNavigate?: () => void;
}) {
  if (!links.length) return null;

  return (
    <section className="space-y-1">
      <div className="px-2 text-xs font-medium uppercase tracking-wide text-muted-foreground">{title}</div>
      <div className="space-y-1">
        {links.map((link) => {
          const active = isActivePath(pathname, link.to);
          const Icon = link.icon;

          return (
            <Button
              key={link.to}
              asChild
              variant={active ? 'secondary' : 'ghost'}
              className={cn('w-full justify-start text-muted-foreground', active && 'text-foreground')}
            >
              <Link to={link.to} aria-current={active ? 'page' : undefined} onClick={onNavigate}>
                <Icon data-icon="inline-start" />
                <span className="truncate">{link.label}</span>
              </Link>
            </Button>
          );
        })}
      </div>
    </section>
  );
}

function AppNavigation({
  visibleNavLinks,
  visibleAdminLinks,
  pathname,
  onNavigate,
}: {
  visibleNavLinks: NavigationLink[];
  visibleAdminLinks: NavigationLink[];
  pathname: string;
  onNavigate?: () => void;
}) {
  return (
    <nav className="flex flex-1 flex-col gap-6 overflow-y-auto p-3" aria-label="Main navigation">
      <NavigationSection title="Workspace" links={visibleNavLinks} pathname={pathname} onNavigate={onNavigate} />
      <Separator />
      <NavigationSection title="Administration" links={visibleAdminLinks} pathname={pathname} onNavigate={onNavigate} />
    </nav>
  );
}

function UserMenu({ user, logout }: { user: User | null; logout: () => void }) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" className="h-10 gap-2 px-2">
          <Avatar className="size-7">
            <AvatarFallback>{getUserInitials(user)}</AvatarFallback>
          </Avatar>
          <span className="hidden max-w-32 truncate text-sm sm:inline">{user?.display_name || user?.email}</span>
          <ChevronDown data-icon="inline-end" className="hidden sm:block" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-64">
        <DropdownMenuLabel>
          <div className="min-w-0">
            <div className="truncate text-sm font-medium text-foreground">{user?.display_name || 'DocuVault user'}</div>
            <div className="truncate text-xs text-muted-foreground">{user?.email}</div>
          </div>
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuGroup>
          <DropdownMenuItem>
            <UserRound />
            {getUserRoleLabel(user)}
          </DropdownMenuItem>
          <DropdownMenuItem onClick={logout} variant="destructive">
            <LogOut />
            Sign out
          </DropdownMenuItem>
        </DropdownMenuGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

export default function Layout({ children }: { children: ReactNode }) {
  const { user, logout, hasAnyPermission } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const visibleNavLinks = useMemo(
    () => navLinks.filter((link) => !link.permissions || hasAnyPermission(link.permissions)),
    [hasAnyPermission]
  );
  const visibleAdminLinks = useMemo(
    () => adminLinks.filter((link) => link.permissions && hasAnyPermission(link.permissions)),
    [hasAnyPermission]
  );

  const currentPage = [...visibleNavLinks, ...visibleAdminLinks].find((link) =>
    isActivePath(location.pathname, link.to)
  );

  const handleSearch = (q: string) => {
    navigate(`/search?q=${encodeURIComponent(q)}`);
  };

  return (
    <div className="flex min-h-svh bg-muted/40 text-foreground">
      <aside className="hidden w-72 shrink-0 border-r bg-background lg:flex lg:flex-col">
        <div className="border-b p-4">
          <BrandBlock />
        </div>

        <AppNavigation
          visibleNavLinks={visibleNavLinks}
          visibleAdminLinks={visibleAdminLinks}
          pathname={location.pathname}
        />

        <div className="border-t p-4">
          <div className="flex items-center gap-3 rounded-lg border bg-muted/40 p-3">
            <Avatar className="size-9">
              <AvatarFallback>{getUserInitials(user)}</AvatarFallback>
            </Avatar>
            <div className="min-w-0 flex-1">
              <div className="truncate text-sm font-medium">{user?.display_name || user?.email}</div>
              <div className="truncate text-xs text-muted-foreground">{getUserRoleLabel(user)}</div>
            </div>
          </div>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex min-h-16 items-center gap-3 border-b bg-background/95 px-3 backdrop-blur lg:px-6">
          <Sheet open={mobileMenuOpen} onOpenChange={setMobileMenuOpen}>
            <SheetTrigger asChild>
              <Button variant="outline" size="icon-lg" className="lg:hidden" aria-label="Open navigation">
                <Menu />
              </Button>
            </SheetTrigger>
            <SheetContent side="left" className="w-80 max-w-[calc(100vw-2rem)] gap-0 p-0">
              <SheetHeader className="border-b pr-12">
                <BrandBlock compact />
                <SheetTitle className="sr-only">DocuVault navigation</SheetTitle>
                <SheetDescription>Navigate DocuVault modules and administration tools.</SheetDescription>
              </SheetHeader>
              <AppNavigation
                visibleNavLinks={visibleNavLinks}
                visibleAdminLinks={visibleAdminLinks}
                pathname={location.pathname}
                onNavigate={() => setMobileMenuOpen(false)}
              />
            </SheetContent>
          </Sheet>

          <div className="hidden min-w-0 sm:block">
            <div className="truncate text-sm font-medium">{currentPage?.label || 'Workspace'}</div>
            <div className="truncate text-xs text-muted-foreground">Secure archive workspace</div>
          </div>

          <SearchBar onSearch={handleSearch} className="ml-auto max-w-xs flex-1 sm:max-w-md" />
          <NotificationsMenu />
          <Badge variant="secondary" className="hidden md:inline-flex">
            {getUserRoleLabel(user)}
          </Badge>
          <UserMenu user={user} logout={logout} />
        </header>

        <main className="min-w-0 flex-1 overflow-auto">
          <div className="mx-auto w-full max-w-[1600px] p-4 sm:p-5 lg:p-6">{children}</div>
        </main>
      </div>
    </div>
  );
}
