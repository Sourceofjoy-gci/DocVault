import { createContext, useContext, useState, useEffect, ReactNode } from 'react';
import { authApi } from '../api/client';
import type { User, AuthTokens } from '../types';
import { authTokenStore } from '../api/authTokenStore';

interface LoginResult {
  passwordChangeRequired: boolean;
}

interface AuthContextType {
  user: User | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  passwordChangeRequired: boolean;
  hasPermission: (permission: string) => boolean;
  hasAnyPermission: (permissions: string[]) => boolean;
  login: (email: string, password: string, rememberMe?: boolean) => Promise<LoginResult>;
  register: (email: string, password: string, displayName: string) => Promise<void>;
  completePasswordChange: (currentPassword: string, newPassword: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | null>(null);
const PASSWORD_CHANGE_EMAIL_KEY = 'password_change_email';

const LEGACY_ROLE_PERMISSIONS: Record<User['role'], string[]> = {
  admin: [
    'users.view', 'users.create', 'users.edit', 'users.deactivate', 'roles.assign',
    'roles.manage', 'audit.view', 'settings.manage', 'reports.access_control',
  ],
  editor: [
    'file.view', 'file.create', 'file.edit.draft', 'file.edit.returned',
    'file.submit_quality_check', 'preliminary.view', 'preliminary.edit',
    'letters_admin.view', 'letters_admin.edit', 'accounts.view', 'accounts.edit',
    'beneficiary.view', 'beneficiary.edit', 'document_index.view', 'document_index.edit',
    'scans.view', 'scans.upload', 'scans.replace', 'scans.download', 'quality.view',
  ],
  viewer: [],
};

function isPasswordChangeRequiredError(error: unknown) {
  const candidate = error as { response?: { status?: number; data?: { detail?: string } } };
  return candidate.response?.status === 403
    && candidate.response.data?.detail === 'Password change required';
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [passwordChangeRequired, setPasswordChangeRequired] = useState(false);

  useEffect(() => {
    let accessTokenIssued = false;

    const restoreSession = async () => {
      try {
        const refresh = await authApi.refresh();
        const tokens: AuthTokens = refresh.data;
        authTokenStore.set(tokens.access_token);
        accessTokenIssued = true;

        if (tokens.password_change_required) {
          if (tokens.account_email) {
            sessionStorage.setItem(PASSWORD_CHANGE_EMAIL_KEY, tokens.account_email);
          }
          setPasswordChangeRequired(true);
          return;
        }

        const me = await authApi.me();
        setUser(me.data);
      } catch (error) {
        if (accessTokenIssued && isPasswordChangeRequiredError(error)) {
          setPasswordChangeRequired(true);
        } else {
          authTokenStore.clear();
          sessionStorage.removeItem(PASSWORD_CHANGE_EMAIL_KEY);
        }
      } finally {
        setIsLoading(false);
      }
    };

    void restoreSession();
  }, []);

  const establishSession = async (tokens: AuthTokens, email?: string): Promise<LoginResult> => {
    authTokenStore.set(tokens.access_token);
    if (tokens.password_change_required) {
      setUser(null);
      setPasswordChangeRequired(true);
      const accountEmail = tokens.account_email || email;
      if (accountEmail) sessionStorage.setItem(PASSWORD_CHANGE_EMAIL_KEY, accountEmail);
      return { passwordChangeRequired: true };
    }

    const me = await authApi.me();
    setUser(me.data);
    setPasswordChangeRequired(false);
    sessionStorage.removeItem(PASSWORD_CHANGE_EMAIL_KEY);
    return { passwordChangeRequired: false };
  };

  const login = async (email: string, password: string, rememberMe = true) => {
    void rememberMe;
    const res = await authApi.login(email, password);
    return establishSession(res.data, email);
  };

  const register = async (email: string, password: string, displayName: string) => {
    await authApi.register(email, password, displayName);
    const res = await authApi.login(email, password);
    await establishSession(res.data, email);
  };

  const completePasswordChange = async (currentPassword: string, newPassword: string) => {
    const email = sessionStorage.getItem(PASSWORD_CHANGE_EMAIL_KEY);
    if (!email) throw new Error('Sign in again before changing your password.');

    await authApi.changePassword(currentPassword, newPassword);
    authTokenStore.clear();
    const res = await authApi.login(email, newPassword);
    if (res.data.password_change_required) {
      throw new Error('The account still requires a password change.');
    }
    await establishSession(res.data);
  };

  const logout = async () => {
    try { await authApi.logout(); } catch { /* clear local state even when the server is unavailable */ }
    authTokenStore.clear();
    sessionStorage.removeItem(PASSWORD_CHANGE_EMAIL_KEY);
    setUser(null);
    setPasswordChangeRequired(false);
    window.location.href = '/login';
  };

  const hasPermission = (permission: string) => {
    if (!user) return false;
    const effectivePermissions = Array.isArray(user.permissions)
      ? user.permissions
      : LEGACY_ROLE_PERMISSIONS[user.role] || [];
    return effectivePermissions.includes(permission);
  };

  const hasAnyPermission = (permissions: string[]) => permissions.some(hasPermission);

  return (
    <AuthContext.Provider value={{
      user,
      isAuthenticated: Boolean(user) && !passwordChangeRequired,
      isLoading,
      passwordChangeRequired,
      hasPermission,
      hasAnyPermission,
      login,
      register,
      completePasswordChange,
      logout,
    }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
};
