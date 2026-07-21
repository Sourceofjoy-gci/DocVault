import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { PasswordChangeRoute, ProtectedRoute } from './AuthRouteGuards';

const auth = vi.hoisted(() => ({
  isAuthenticated: false,
  isLoading: false,
  passwordChangeRequired: false,
}));

vi.mock('../context/AuthContext', () => ({ useAuth: () => auth }));
vi.mock('./Layout', () => ({ default: ({ children }: { children: React.ReactNode }) => <>{children}</> }));
vi.mock('../pages/ChangePassword', () => ({ default: () => <div>change-password-page</div> }));

function RoutesUnderTest({ initial = '/files' }: { initial?: string }) {
  return (
    <MemoryRouter initialEntries={[initial]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <Routes>
        <Route path="/login" element={<div>login-page</div>} />
        <Route path="/files" element={<ProtectedRoute><div>files-page</div></ProtectedRoute>} />
        <Route path="/change-password" element={<PasswordChangeRoute />} />
      </Routes>
    </MemoryRouter>
  );
}

describe('auth route guards', () => {
  afterEach(() => {
    cleanup();
    Object.assign(auth, { isAuthenticated: false, isLoading: false, passwordChangeRequired: false });
  });

  it('redirects a forced-password user away from protected routes', () => {
    auth.passwordChangeRequired = true;
    render(<RoutesUnderTest />);
    expect(screen.getByText('change-password-page')).toBeTruthy();
  });

  it('does not expose the password-change page to a normal authenticated user', () => {
    auth.isAuthenticated = true;
    render(<RoutesUnderTest initial="/change-password" />);
    expect(screen.getByText('files-page')).toBeTruthy();
  });
});
