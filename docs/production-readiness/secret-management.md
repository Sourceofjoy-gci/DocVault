# Production secret management and rotation

DocuVault does not store production secret values in Git, Compose environment
files, CI variables printed to logs, image layers, backups, or support bundles.
Operations must generate each value with a cryptographically secure generator,
store it in the organisation-approved secret manager, and inject it into the
runtime environment immediately before `docker compose` renders the production
overlay. Access is limited to the workload identity and designated operators.
Redis credentials and TLS material are materialized as root-readable files and
mounted as Compose secrets; Redis builds its protected runtime configuration in
the container so the password never appears in image metadata or process
arguments. The OpenSearch healthcheck uses a secret-manager-generated curl
configuration file containing its monitoring credential and CA policy.
The API and worker receive only `/run/secrets/...` paths for database and Redis
DSNs, MinIO/OpenSearch runtime credentials, and JWT signing material. A one-shot
`production-preflight` container reads all credential classes, reports names
only, and must succeed before either application service can start. PostgreSQL,
MinIO, Grafana, Keycloak, and OpenSearch bootstrap credentials are likewise
file-mounted or exported only inside their runtime wrapper; they are absent from
the rendered container environment.

## Required controls

- Use distinct least-privileged identities for PostgreSQL, Redis, object storage,
  OpenSearch, Grafana, Keycloak, the API, and workers. Never reuse a password.
- Grant database and bucket access only to the named DocuVault database/bucket;
  administrative/root credentials are bootstrap-only and removed from runtime.
- Mask secret-manager output in CI. Do not run `docker compose config`, `env`, or
  shell tracing after injection. Retain only redacted key names as evidence.
- Health endpoints and support bundles report dependency state, never exception
  text, connection strings, request headers, environment values, or credentials.
- Create the first administrator through an approved, audited identity/bootstrap
  workflow using a unique generated password; force rotation at first sign-in.

## Rotation schedule

Rotate service credentials, administrator credentials, API tokens, and webhook
secrets at least every 90 days; rotate JWT signing material at least every 180
days. Rotate immediately after suspected exposure, staff access removal, or a
secret-manager policy alert. Record owner, secret version, time, validation, and
retirement time in the change record without recording the value.

## Zero/low-downtime procedure

1. Back up affected durable data and confirm rollback ownership.
2. Create a new secret-manager version and, where supported, a second active
   service credential with identical least-privileged grants.
3. For JWT signing, publish both verification keys, switch the signer to the new
   key, and retain the previous verification key for the maximum token lifetime.
4. For API tokens and webhook secrets, issue a second token/secret, update the
   consumer, verify signed traffic, then revoke the old value.
5. Restart/roll workloads with the new secret reference; never place the value on
   a command line. Run readiness and a read/write staging smoke test.
6. Revoke the old credential after all instances and consumers have converged.
   For a compromised administrator credential, revoke sessions before validation.
7. Verify old authentication fails, new authentication succeeds, data remains
   intact, logs are redacted, and the observed interruption is within the change
   window. Restore the old *reference* only if rollback is required and safe.

Staging must rehearse each credential class before production approval. The
approved secret manager, rotation evidence, staging duration, and any downtime
remain organisational release-gate evidence and cannot be established by source
code alone.
