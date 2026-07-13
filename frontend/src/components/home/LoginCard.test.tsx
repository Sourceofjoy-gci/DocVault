import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { useAuth } from '../../context/AuthContext';
import LoginCard from './LoginCard';

vi.mock('../../context/AuthContext', () => ({
  useAuth: vi.fn(),
}));

function CurrentPath() {
  return <output aria-label="current path">{useLocation().pathname}</output>;
}

describe('LoginCard', () => {
  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it('keeps the user on login and shows an error when credentials are rejected', async () => {
    const login = vi.fn().mockRejectedValueOnce({ response: { status: 401 } });
    vi.mocked(useAuth).mockReturnValue({
      login,
      isAuthenticated: false,
      isLoading: false,
      user: null,
      passwordChangeRequired: false,
      hasPermission: vi.fn(() => false),
      hasAnyPermission: vi.fn(() => false),
      register: vi.fn(),
      completePasswordChange: vi.fn(),
      logout: vi.fn(),
    });

    render(
      <MemoryRouter
        initialEntries={['/login']}
        future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
      >
        <LoginCard />
        <CurrentPath />
      </MemoryRouter>,
    );

    fireEvent.change(screen.getByLabelText('Email address'), {
      target: { value: 'clerk@example.test' },
    });
    fireEvent.change(screen.getByLabelText('Password'), {
      target: { value: 'wrong-password' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Sign In' }));

    await waitFor(() => {
      expect(screen.getByText('Invalid email or password. Please check your credentials and try again.')).toBeTruthy();
    });
    expect(screen.getByLabelText('current path').textContent).toBe('/login');
    expect(login).toHaveBeenCalledWith('clerk@example.test', 'wrong-password', false);
  });
});
