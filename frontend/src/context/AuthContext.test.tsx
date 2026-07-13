import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { AuthProvider, useAuth } from './AuthContext';
import { authApi } from '../api/client';
import { authTokenStore } from '../api/authTokenStore';

vi.mock('../api/client', () => ({
  authApi: {
    refresh: vi.fn(),
    login: vi.fn(),
    me: vi.fn(),
    changePassword: vi.fn(),
    logout: vi.fn(),
    register: vi.fn(),
  },
}));

const user = {
  id: 'user-1',
  email: 'clerk@example.test',
  display_name: 'Court Clerk',
  role: 'editor' as const,
  is_active: true,
};

function Probe() {
  const auth = useAuth();
  return (
    <div>
      <span>{auth.isLoading ? 'loading' : auth.isAuthenticated ? 'authenticated' : 'signed-out'}</span>
      <span>{auth.passwordChangeRequired ? 'password-change-required' : 'normal-session'}</span>
      <button onClick={() => void auth.login('clerk@example.test', 'Temporary1!')}>login</button>
      <button onClick={() => void auth.completePasswordChange('Temporary1!', 'Permanent123!').catch(() => undefined)}>change</button>
    </div>
  );
}

describe('AuthProvider', () => {
  afterEach(cleanup);

  beforeEach(() => {
    vi.clearAllMocks();
    sessionStorage.clear();
    authTokenStore.clear();
  });

  it('settles as unauthenticated on a fresh load with no refresh cookie', async () => {
    vi.mocked(authApi.refresh).mockRejectedValueOnce(new Error('no session'));

    render(<AuthProvider><Probe /></AuthProvider>);

    expect(screen.getByText('loading')).toBeTruthy();
    await waitFor(() => expect(screen.getByText('signed-out')).toBeTruthy());
    expect(authTokenStore.get()).toBeNull();
    expect(authApi.me).not.toHaveBeenCalled();
  });

  it('honors password_change_required without calling a restricted endpoint', async () => {
    vi.mocked(authApi.refresh).mockRejectedValueOnce(new Error('no session'));
    vi.mocked(authApi.login).mockResolvedValueOnce({
      data: { access_token: 'forced-token', token_type: 'bearer', password_change_required: true },
    } as never);

    render(<AuthProvider><Probe /></AuthProvider>);
    await waitFor(() => expect(screen.getByText('signed-out')).toBeTruthy());
    await act(async () => fireEvent.click(screen.getByRole('button', { name: 'login' })));

    expect(screen.getByText('password-change-required')).toBeTruthy();
    expect(authApi.me).not.toHaveBeenCalled();
    expect(sessionStorage.getItem('password_change_email')).toBe('clerk@example.test');
  });

  it('changes the forced password and establishes a normal authenticated session', async () => {
    vi.mocked(authApi.refresh).mockRejectedValueOnce(new Error('no session'));
    vi.mocked(authApi.login)
      .mockResolvedValueOnce({ data: { access_token: 'forced-token', token_type: 'bearer', password_change_required: true } } as never)
      .mockResolvedValueOnce({ data: { access_token: 'normal-token', token_type: 'bearer', password_change_required: false } } as never);
    vi.mocked(authApi.changePassword).mockResolvedValueOnce({ data: undefined } as never);
    vi.mocked(authApi.me).mockResolvedValueOnce({ data: user } as never);

    render(<AuthProvider><Probe /></AuthProvider>);
    await waitFor(() => expect(screen.getByText('signed-out')).toBeTruthy());
    await act(async () => fireEvent.click(screen.getByRole('button', { name: 'login' })));
    await act(async () => fireEvent.click(screen.getByRole('button', { name: 'change' })));

    expect(authApi.changePassword).toHaveBeenCalledWith('Temporary1!', 'Permanent123!');
    expect(authApi.login).toHaveBeenLastCalledWith('clerk@example.test', 'Permanent123!');
    expect(screen.getByText('authenticated')).toBeTruthy();
    expect(screen.getByText('normal-session')).toBeTruthy();
    expect(authTokenStore.get()).toBe('normal-token');
  });

  it('uses account_email from a forced refresh to complete the flow in a new tab', async () => {
    vi.mocked(authApi.refresh).mockResolvedValueOnce({
      data: {
        access_token: 'forced-refresh-token',
        token_type: 'bearer',
        password_change_required: true,
        account_email: 'clerk@example.test',
      },
    } as never);
    vi.mocked(authApi.changePassword).mockResolvedValueOnce({ data: undefined } as never);
    vi.mocked(authApi.login).mockResolvedValueOnce({
      data: { access_token: 'normal-token', token_type: 'bearer', password_change_required: false },
    } as never);
    vi.mocked(authApi.me).mockResolvedValueOnce({ data: user } as never);

    render(<AuthProvider><Probe /></AuthProvider>);
    await waitFor(() => expect(screen.getByText('password-change-required')).toBeTruthy());
    expect(sessionStorage.getItem('password_change_email')).toBe('clerk@example.test');
    await act(async () => fireEvent.click(screen.getByRole('button', { name: 'change' })));

    expect(authApi.login).toHaveBeenCalledWith('clerk@example.test', 'Permanent123!');
    expect(screen.getByText('authenticated')).toBeTruthy();
  });
});
