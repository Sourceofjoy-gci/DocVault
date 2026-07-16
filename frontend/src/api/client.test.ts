import { describe, expect, it } from 'vitest';
import { shouldRedirectOnUnauthorized } from './client';

describe('authentication redirects', () => {
  it('does not redirect credential requests on a 401', () => {
    expect(
      shouldRedirectOnUnauthorized({
        response: { status: 401 },
        config: { skipAuthRedirect: true },
      })
    ).toBe(false);
  });

  it('redirects protected requests on a 401', () => {
    expect(
      shouldRedirectOnUnauthorized({
        response: { status: 401 },
        config: {},
      })
    ).toBe(true);
  });
});
