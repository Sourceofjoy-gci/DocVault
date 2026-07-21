# Identity, session, and privileged-access policy

## Enforced application controls

- Production rejects public registration. Development and test may enable it; the only approved default public role is `viewer`.
- Access JWTs are short lived (production configuration permits 5–60 minutes) and are held only in browser memory. They are never written to local or session storage.
- Refresh tokens are sent only in an `HttpOnly`, `SameSite=Strict` cookie scoped to `/api/v1/auth`; staging and production cookies are `Secure`.
- Refresh tokens are hashed in `refresh_sessions`, rotated on every use, and server-side revocable. Reuse of a rotated token revokes all refresh sessions for the account and creates an audit event.
- Logout, account deactivation, administrator password reset, user password change, and role removal revoke the affected account's refresh sessions.
- Failed and successful login, logout, refresh-token reuse, bootstrap, and password-change events are stored in the audit log. Production database roles must deny application users UPDATE/DELETE access to audit rows.
- Production enables application-side one-minute abuse budgets for login (10), registration (5), refresh (30), API-token routes (20), webhook routes (30), and anonymous-upload routes (10), per source address. Forwarded client addresses are accepted only when the immediate peer belongs to the operator-configured `TRUSTED_PROXY_CIDRS`; otherwise forwarded headers are ignored. The ingress must add a shared/distributed limiter because application workers do not share in-memory counters.

## One-time administrator bootstrap

After migrations, run this once inside the backend production container:

```sh
python -m app.scripts.bootstrap_admin --email named-admin@example.org --display-name "Named Administrator"
```

The command reads a unique temporary password without command-line exposure, refuses to run when an administrator already exists, assigns the System Administrator role, records `admin.bootstrap`, and marks the account for mandatory password change. The temporary credential must be transferred out of band and destroyed after first use. Until `/api/v1/auth/change-password` succeeds, all normal authenticated application endpoints reject that account.

No migration creates a known administrator or known password.

## Organizational release gates

These controls require organizational decisions or external identity/infrastructure and block production approval until evidence is attached to the release record:

1. Select and configure the authoritative IdP, SSO protocol, phishing-resistant MFA requirement, break-glass accounts, and privileged step-up policy. Local passwords are an interim bootstrap path, not an MFA substitute.
2. Approve password length/history, failed-login lockout, recovery identity proofing, and help-desk reset procedures. The application currently enforces 8 characters for existing user creation and 12 for self-service password changes; production policy must decide whether stronger rules or IdP-only authentication are required.
3. Approve idle and absolute session lifetimes. Current maximums are the configured access lifetime and seven-day refresh lifetime; inactivity beyond the access lifetime requires refresh.
4. Configure a shared ingress/WAF rate limiter for every listed abuse-sensitive route and retain test evidence from the deployed topology.
5. Protect audit tables with separate database ownership, append-only permissions, retention, integrity monitoring, and external/WORM export. Application audit records alone are not tamper-resistant against a database administrator.
6. Approve account recovery, lost-MFA, employee termination, dormant-account review, API-token rotation, and break-glass review runbooks.

## Browser security review decision

Approved application design: memory-only access token plus rotated server-side refresh session in a scoped `HttpOnly` cookie. This removes refresh credentials from JavaScript-readable storage. `SameSite=Strict` is the primary CSRF control for refresh/logout, and the production HTTPS boundary supplies `Secure`. Any future cross-site deployment must add explicit CSRF tokens before relaxing SameSite.
