import { beforeEach, describe, expect, it } from 'vitest';

import { authTokenStore } from './authTokenStore';

describe('authTokenStore', () => {
  beforeEach(() => {
    localStorage.clear();
    sessionStorage.clear();
    authTokenStore.clear();
  });

  it('keeps access tokens in memory instead of browser storage', () => {
    authTokenStore.set('access-token');

    expect(authTokenStore.get()).toBe('access-token');
    expect(localStorage.getItem('access_token')).toBeNull();
    expect(sessionStorage.getItem('access_token')).toBeNull();
  });
});
