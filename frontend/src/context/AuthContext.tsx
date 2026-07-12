import { createContext, useContext, useState, useEffect, ReactNode } from 'react';
import { authApi } from '../api/client';
import type { User, AuthTokens } from '../types';

interface AuthContextType {
  user: User | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  hasPermission: (permission: string) => boolean;
  hasAnyPermission: (permissions: string[]) => boolean;
  login: (email: string, password: string, rememberMe?: boolean) => Promise<void>;
  register: (email: string, password: string, displayName: string) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextType | null>(null);

const LEGACY_ROLE_PERMISSIONS: Record<User['role'], string[]> = {
  admin: [
    'users.view',
    'users.create',
    'users.edit',
    'users.deactivate',
    'roles.assign',
    'roles.manage',
    'audit.view',
    'settings.manage',
    'reports.access_control',
  ],
  editor: [
    'file.view',
    'file.create',
    'file.edit.draft',
    'file.edit.returned',
    'file.submit_quality_check',
    'preliminary.view',
    'preliminary.edit',
    'letters_admin.view',
    'letters_admin.edit',
    'accounts.view',
    'accounts.edit',
    'beneficiary.view',
    'beneficiary.edit',
    'document_index.view',
    'document_index.edit',
    'scans.view',
    'scans.upload',
    'scans.replace',
    'scans.download',
    'quality.view',
  ],
  viewer: [],
};

const getStoredAccessToken = () => localStorage.getItem('access_token') || sessionStorage.getItem('access_token');

const clearStoredTokens = () => {
  localStorage.removeItem('access_token');
  localStorage.removeItem('refresh_token');
  sessionStorage.removeItem('access_token');
  sessionStorage.removeItem('refresh_token');
};

const storeTokens = (tokens: AuthTokens, rememberMe: boolean) => {
  clearStoredTokens();
  const storage = rememberMe ? localStorage : sessionStorage;
  storage.setItem('access_token', tokens.access_token);
  storage.setItem('refresh_token', tokens.refresh_token);
};

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    const token = getStoredAccessToken();
    if (token) {
      authApi.me()
        .then((res: { data: User }) => setUser(res.data))
        .catch(() => {
          clearStoredTokens();
        })
        .finally(() => setIsLoading(false));
    } else {
      setIsLoading(false);
    }
  }, []);

  const login = async (email: string, password: string, rememberMe = true) => {
    const res = await authApi.login(email, password);
    const tokens: AuthTokens = res.data;
    storeTokens(tokens, rememberMe);
    const me = await authApi.me();
    setUser(me.data);
  };

  const register = async (email: string, password: string, displayName: string) => {
    const res = await authApi.register(email, password, displayName);
    const tokens: AuthTokens = res.data;
    storeTokens(tokens, true);
    const me = await authApi.me();
    setUser(me.data);
  };

  const logout = () => {
    authApi.logout().catch(() => {});
    clearStoredTokens();
    setUser(null);
    window.location.href = '/login';
  };

  const hasPermission = (permission: string) => {
    if (!user) return false;
    const effectivePermissions = Array.isArray(user.permissions)
      ? user.permissions
      : LEGACY_ROLE_PERMISSIONS[user.role] || [];
    return effectivePermissions.includes(permission);
  };

  const hasAnyPermission = (permissions: string[]) => permissions.some((permission) => hasPermission(permission));

  return (
    <AuthContext.Provider value={{ user, isAuthenticated: !!user, isLoading, hasPermission, hasAnyPermission, login, register, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
};
