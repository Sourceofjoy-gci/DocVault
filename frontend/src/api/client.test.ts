import { describe, expect, it } from 'vitest';
import { shouldRedirectOnUnauthorized } from './client';

describe('unauthorized response handling', () => {
  it('does not redirect requests explicitly marked as expected authentication failures', () => {
    expect(shouldRedirectOnUnauthorized({
      response: { status: 401 },
      config: { skipAuthRedirect: true },
    })).toBe(false);
  });

  it('keeps the login form open when credentials are rejected', () => {
    expect(shouldRedirectOnUnauthorized({
      response: { status: 401 },
      config: { url: '/api/v1/auth/login' },
    })).toBe(false);
  });

  it('does not redirect when a refresh request finds no authenticated session', () => {
    expect(shouldRedirectOnUnauthorized({
      response: { status: 401 },
      config: { url: '/api/v1/auth/refresh' },
    })).toBe(false);
  });

  it('keeps the forced-password form open when the current password is rejected', () => {
    expect(shouldRedirectOnUnauthorized({
      response: { status: 401 },
      config: { url: '/api/v1/auth/change-password' },
    })).toBe(false);
  });

  it('redirects for an unauthorized protected API request', () => {
    expect(shouldRedirectOnUnauthorized({
      response: { status: 401 },
      config: { url: '/api/v1/auth/me' },
    })).toBe(true);
  });
});
