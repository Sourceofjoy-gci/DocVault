# DocuVault Production Readiness Plan

## Objective

Prepare DocuVault for a controlled production launch with reproducible artifacts, secure configuration, recoverable data, measurable reliability, operational ownership, and documented go/no-go evidence.

This plan covers release preparation and verification. Production is approved only when every required task is complete, its evidence is linked from the release record, and no unresolved blocker remains.

## Current readiness evidence (2026-07-12)

- The application is a Docker Compose stack containing FastAPI, React/Vite, PostgreSQL, Redis/Celery, MinIO, OpenSearch, Nginx, Prometheus, Grafana, Traefik, and optional Keycloak.
- `docker compose config --quiet` passes.
- Alembic reports one migration head: `024_add_business_rbac`.
- The backend suite executed 175 test cases and completed with `173 passed, 1 failed, 1 skipped` in 272 seconds. The failure was `tests/test_opensearch.py` because `opensearchpy` was not installed in the local Python environment. The run also emitted approximately 2,800 warnings.
- Frontend tests and the production build could not start in the current Windows sandbox because esbuild was denied access while resolving the Vite/Vitest configuration. These checks must be repeated in a clean CI runner.
- There is no repository CI workflow.
- The current branch contains a large, uncommitted feature change set. A clean release candidate has not been established.
- The production Compose file includes development/default credentials, mutable image tags, exposed infrastructure ports, disabled OpenSearch security, a development-mode Keycloak command, and a frontend arrangement that depends on a host-built `frontend/dist` directory.
- The backend image runs migrations during every API container start and runs as the default root user.
- The readiness endpoint returns HTTP 200 even when dependencies are degraded and checks only PostgreSQL and MinIO.
- Prometheus currently scrapes only itself; application counters are declared but no request middleware updates them.
- Backup and restore endpoints currently create database manifests and queue no-op Celery wrappers. They do not create or restore database or object-store backups.
- A known default administrator (`admin@example.com` / `admin123`) is inserted by migration `002_seed_admin_user`.
- Public registration creates an `editor` user, refresh tokens are stored in browser storage, logout does not revoke tokens, and no login or public-upload rate limiting is present.

## Release gates

| Gate | Required result | Tasks |
|---|---|---|
| G1 — Release candidate | A clean, reproducible commit passes mandatory CI checks. | 1–3 |
| G2 — Security approval | Configuration, identity, infrastructure, and artifacts pass the approved security controls. | 4–7 |
| G3 — Recoverability and reliability | Migrations, backups, health behavior, capacity, monitoring, and alerts are proven in a production-like environment. | 8–12 |
| G4 — Operational acceptance | UAT, runbooks, staging deployment, rollback, and ownership are signed off. | 13–15 |
| G5 — Production launch | The exact approved artifact is deployed through a controlled rollout and passes the launch success criteria. | 16 |

## Milestone 1 — Establish a releasable baseline

### Task 1: Freeze and approve the production release scope

#### Goal

Create one unambiguous release candidate scope so production preparation is performed against stable, reviewable code rather than a moving worktree.

#### Background

The `prd-missing-features` branch currently contains a large uncommitted change set in backend, frontend, migrations, tests, and documentation. Existing intentional deferrals are recorded in `docs/prd-acceptance-checklist.md`.

#### Acceptance criteria

- Every intended change is reviewed, committed, and associated with the release candidate.
- Product, engineering, operations, security, and business owners are named in a release record.
- Included features, intentional deferrals, known limitations, target environment, maintenance window, and launch success criteria are approved.
- The release commit and version are immutable after G1; later changes create a new candidate.
- The release worktree is clean.

#### Verify

- Run `git status --porcelain` and confirm it returns no output.
- Run `git log -1 --format='%H %s'` and record the commit SHA in the release record.
- Compare the release scope with `docs/prd-acceptance-checklist.md` and obtain named approvals.

#### Must not change

- Do not silently include currently deferred PRD features.
- Do not discard or overwrite the existing uncommitted work while establishing the candidate.

### Task 2: Establish mandatory CI release gates

#### Goal

Make every release candidate pass the same automated checks in a clean runner before it can be built or deployed.

#### Background

There is no CI workflow. Local backend verification currently has one dependency-related failure and thousands of warnings; local frontend verification is blocked by the current sandbox.

#### Acceptance criteria

- CI installs dependencies from lock files in clean, pinned runtime versions.
- CI runs backend tests, frontend tests, TypeScript compilation, frontend production build, migration graph validation, Compose validation, and production image builds.
- The OpenSearch dependency failure is resolved in the clean backend environment.
- Test results, coverage, warnings, build logs, and artifacts are retained for the release record.
- Required checks block merge and release on failures, unexpected skips, migration divergence, or a failed build.
- A warning-reduction policy exists, with release-blocking warnings explicitly defined.

#### Verify

- Run `python -m pytest -q` in the clean backend job and confirm all tests pass within the agreed timeout.
- Run `npm ci`, `npm test`, and `npm run build` in the clean frontend job.
- Run `python -m alembic heads` and confirm exactly one expected head.
- Run `docker compose config --quiet` and build every production image from scratch.
- Re-run the required workflow on the release commit and attach the successful run URL to the release record.

#### Depends on

- Task 1.

### Task 3: Produce immutable, reproducible production artifacts

#### Goal

Build versioned API, worker, and frontend artifacts once, scan them, and deploy the same digests through staging and production.

#### Background

The frontend Dockerfile starts Vite's development server, Nginx serves a host-mounted `frontend/dist`, the API image runs as root, and several infrastructure images use mutable `latest` tags.

#### Acceptance criteria

- The frontend is built in a multi-stage image and served as static production assets without a host bind mount.
- API and worker images use pinned base images, contain only runtime dependencies, run as a non-root user, and do not contain source-only secrets or test data.
- All service images are pinned to approved immutable versions or digests.
- Images include version, commit, and build-time metadata and are published under immutable tags.
- An SBOM and vulnerability scan are generated for each application image.
- Staging and production reference identical application image digests.

#### Verify

- Build the stack from a clean checkout without a pre-existing `frontend/dist` directory.
- Run `docker image inspect` and confirm the configured runtime user is non-root and the release labels match the candidate SHA.
- Run the approved image/SBOM scanner and attach results.
- Compare staging and production application image digests before production approval.

#### Depends on

- Task 2.

## Milestone 2 — Secure the production boundary

### Task 4: Enforce production configuration and secret management

#### Goal

Ensure production cannot start with development credentials, insecure defaults, or missing environment-specific values.

#### Background

Default PostgreSQL, MinIO, Grafana, Keycloak, and JWT credentials are present in Compose, `.env.example`, configuration defaults, README instructions, and the seeded-admin migration.

#### Acceptance criteria

- Production secrets are generated outside the repository, stored in the approved secret manager, rotated on a defined schedule, and injected only at runtime.
- Production startup fails clearly when required secrets, endpoints, environment mode, allowed hosts, or security settings are absent or unsafe.
- Development defaults remain confined to an explicitly development-only profile.
- Database, object storage, Redis, OpenSearch, Grafana, identity-provider, and JWT credentials are unique and least-privileged.
- Logs, health responses, CI output, backups, and support bundles do not expose secret values.
- A documented rotation procedure covers JWT signing material, service credentials, API tokens, webhook secrets, and administrator credentials.

#### Verify

- Start the production configuration with each required value removed and confirm startup fails before accepting traffic.
- Run `rg -n -i 'changeme|admin123|docuvaultsecret|dev-secret'` over deployable configuration and confirm no production fallback remains.
- Validate secret rotation in staging without data loss or prolonged downtime.
- Review runtime environment and logs using redacted output and confirm secrets are absent.

#### Depends on

- Task 3.

### Task 5: Harden network exposure, transport, and service configuration

#### Goal

Expose only the intended HTTPS application boundary and protect all internal traffic and administrative endpoints.

#### Background

The current Compose file publishes API, MinIO console, OpenSearch, Grafana, Prometheus, Traefik, and optional Keycloak ports; OpenSearch security and certificate verification are disabled; MinIO and OpenSearch clients use HTTP.

#### Acceptance criteria

- Only the approved ingress endpoint is externally reachable; data stores, queues, search, metrics, and administration ports are restricted to private networks or an authenticated administration path.
- TLS is enforced at ingress with approved certificates, modern protocols, redirect behavior, and renewal monitoring.
- Service-to-service encryption and authentication meet the hosting environment's standard.
- OpenSearch security is enabled and certificate verification is not disabled in production.
- Nginx/ingress applies request-size limits, timeouts, forwarded-header handling, HSTS, CSP, frame, MIME-sniffing, and referrer protections appropriate to the application.
- API documentation, health details, and metrics are disabled publicly or protected with explicit access controls.
- Containers have restart policies, read-only filesystems where possible, dropped capabilities, resource limits, and isolated networks.

#### Verify

- Run an external port scan against staging and confirm only approved ports are reachable.
- Run the approved TLS and HTTP-header tests against staging.
- Attempt unauthenticated access to metrics, administrative consoles, detailed health, and API documentation and confirm it is denied.
- Inspect the effective deployment configuration and confirm internal services are not published to public interfaces.

#### Depends on

- Task 4.

### Task 6: Harden identity, session, and privileged access flows

#### Goal

Prevent account takeover, uncontrolled account creation, persistent stolen sessions, and default privileged access.

#### Background

Migration `002_seed_admin_user` creates a known administrator, public registration creates editors, access and refresh tokens are stored in browser storage, refresh tokens are not server-side revocable, and logout is client-side only.

#### Acceptance criteria

- Production administrator bootstrap is a one-time, audited procedure with forced credential change and no known default password.
- Public registration is disabled unless explicitly approved; otherwise it uses an approved default role, verification, and abuse controls.
- Password, lockout, MFA/SSO, recovery, inactivity, and privileged-session policies are documented and enforced according to organizational requirements.
- Refresh tokens are rotated, revocable, bound to a session record, and protected from browser script access using the approved session design.
- Logout, user deactivation, password reset, and role removal invalidate relevant active sessions.
- Login, registration, refresh, API-token, webhook, and anonymous upload endpoints have tested rate and abuse limits.
- RBAC and resource-permission tests prove least privilege, separation of duties, and no cross-workspace access.

#### Verify

- Apply all migrations to an empty production-mode database and confirm no known administrator credential is usable.
- Execute positive and negative authentication, session invalidation, rate-limit, RBAC, and cross-workspace test cases.
- Confirm privileged actions and failed authentication attempts create tamper-resistant audit entries.
- Complete a security review of browser token handling and record the approved design.

#### Depends on

- Task 4.

### Task 7: Complete application and supply-chain security assurance

#### Goal

Demonstrate that the release candidate has no unacceptable known vulnerabilities and that high-risk document workflows are safely controlled.

#### Background

DocuVault accepts anonymous and authenticated uploads, processes archives, exposes webhooks and import URIs, and stores sensitive judiciary records. Production assurance must cover both dependencies and application behavior.

#### Acceptance criteria

- Secret scanning, dependency auditing, SAST, container scanning, license review, and SBOM generation run in CI.
- No unresolved critical vulnerability exists; high vulnerabilities require documented risk acceptance with owner and expiry.
- Threat modeling covers authentication, authorization, uploads/ZIP extraction, malware handling, object access, search indexing, webhooks/SSRF, imports, backups, audit integrity, and administrative actions.
- Malware scanning is operational, fail-closed where required, observable, and tested with the approved harmless test signature.
- Uploads enforce size, type, archive expansion, path traversal, quota, and storage-key protections.
- An independent penetration test or security review is complete and all launch-blocking findings are closed.

#### Verify

- Run the approved CI security jobs against the release commit and attach reports.
- Execute the security regression suite and documented abuse cases in staging.
- Upload the approved harmless malware test file and confirm quarantine, alerting, access denial, audit, and authorized disposition behavior.
- Review the finding register and confirm all launch-blocking findings are closed or formally accepted.

#### Depends on

- Tasks 3, 5, and 6.

## Milestone 3 — Prove data safety and reliable operation

### Task 8: Rehearse schema migration and data compatibility

#### Goal

Prove that the full migration chain can safely move production-shaped data to the release schema and that failure recovery is understood.

#### Background

The repository currently has one Alembic head through revision `024_add_business_rbac`, and the API image automatically runs `alembic upgrade head` at process startup.

#### Acceptance criteria

- Migration execution is a controlled release step with one elected runner, not a race between API replicas.
- The full migration chain succeeds on an empty database and on a sanitized production-sized snapshot.
- Pre-migration backup, validation queries, duration, lock behavior, capacity needs, and application compatibility are documented.
- Every migration has an approved rollback or forward-fix strategy; irreversible operations require explicit approval.
- Post-migration checks prove row counts, constraints, critical relationships, roles, permissions, and document metadata remain valid.

#### Verify

- Run `alembic upgrade head` against empty and production-like staging databases.
- Run `alembic current` and confirm the expected release revision.
- Execute the approved pre/post data validation queries and compare results.
- Rehearse the rollback or forward-fix path within the allowed recovery window.

#### Depends on

- Tasks 1 and 4.

### Task 9: Implement and prove backup and disaster recovery

#### Goal

Produce encrypted, retained, off-host backups and prove DocuVault can be restored within approved recovery objectives.

#### Background

The existing backup API stores counts and metadata only. Its Celery backup and restore tasks return placeholder dictionaries and do not copy PostgreSQL or MinIO data.

#### Acceptance criteria

- Business owners approve RPO and RTO for PostgreSQL records, MinIO objects, configuration, audit data, and search rebuilds.
- Automated backups capture consistent PostgreSQL and object-store state, are encrypted, integrity-checked, access-controlled, retained, monitored, and stored outside the failure domain.
- Backup jobs have real success/failure state, durable logs, alerts, and an auditable operator trail.
- Restore reconstructs a clean environment, reconciles database/object references, and rebuilds derived OpenSearch data.
- A full restore drill proves the approved RPO/RTO and verifies representative file download, preview, search, permission, legal-hold, and audit behavior.
- Backup deletion, retention, legal hold, and key-loss procedures are documented.

#### Verify

- Trigger a scheduled-equivalent backup in staging and verify artifacts, encryption, checksums, retention metadata, and alert behavior.
- Destroy an isolated test environment, restore only from documented backup materials, and record elapsed time and data-loss window.
- Compare database counts and sampled object checksums before backup and after restore.
- Run core document lifecycle and governance smoke tests against the restored environment.

#### Depends on

- Task 8.

### Task 10: Make health, dependency, and failure behavior production-safe

#### Goal

Ensure traffic is accepted only by healthy instances and dependency failures produce bounded, diagnosable degradation.

#### Background

`/ready` currently checks only PostgreSQL and MinIO and returns HTTP 200 when degraded. The Celery health check only proves Redis connectivity, and API startup does not validate all mandatory configuration.

#### Acceptance criteria

- Liveness, readiness, and startup probes have distinct semantics and correct non-2xx failure responses.
- Readiness checks all dependencies required for safe request handling, while optional dependency failure has documented degraded behavior.
- Worker health proves a worker can consume and complete a test task, not only that Redis responds.
- Database pools, HTTP/S3/search clients, queues, and proxy layers have explicit timeouts, bounded retries, backoff, and circuit/degradation behavior.
- API and workers support graceful shutdown, stop accepting new work, and finish or safely requeue in-flight operations.
- Service restart, replica, resource, disk, queue, and dependency-failure policies are documented and tested.

#### Verify

- Stop each dependency in staging and assert probe status, user-visible behavior, logs, metrics, and alerts match the failure matrix.
- Terminate API and worker instances during uploads and queued jobs and confirm no corruption or lost work.
- Run startup with invalid configuration and confirm the service fails before becoming ready.
- Confirm the deployment platform removes degraded instances from traffic.

#### Depends on

- Tasks 4 and 5.

### Task 11: Deliver production observability, SLOs, and alerting

#### Goal

Give operators enough signals to detect, diagnose, and respond to failures before users or data are materially affected.

#### Background

Prometheus currently scrapes only itself. Application metrics are declared but request instrumentation is absent, logs use startup/shutdown `print` statements, and no alert rules or provisioned dashboards exist.

#### Acceptance criteria

- Service-level indicators and objectives are approved for availability, latency, error rate, upload success, background-job completion, search freshness, and backup success.
- Structured logs include timestamp, severity, service, environment, release, request/correlation ID, actor where appropriate, and redacted error context.
- Prometheus scrapes API, worker/queue, data-store, ingress, and host/platform signals required by the SLOs.
- Metrics avoid unbounded labels and expose request rate, errors, latency, saturation, queue age/depth, storage, database pool, dependency health, and backup outcomes.
- Versioned dashboards and actionable alerts are provisioned automatically.
- Every alert has severity, threshold rationale, owner, notification route, and runbook; test alerts reach the on-call channel.
- Audit logging is durable and separated from ordinary application logging according to retention requirements.

#### Verify

- Generate known traffic and failures in staging and confirm logs, metrics, traces/correlation, dashboards, and alerts identify the affected request and component.
- Query Prometheus targets and confirm all required targets are healthy.
- Fire each critical alert through its supported test path and record delivery and acknowledgement.
- Review dashboards and runbooks with the designated on-call team.

#### Depends on

- Tasks 3 and 10.

### Task 12: Validate performance, capacity, and resilience targets

#### Goal

Prove the production topology handles expected and peak judiciary workloads without breaching approved user or recovery targets.

#### Background

No load, soak, capacity, or scalability baseline is documented. The current Compose topology uses single instances and minimal OpenSearch memory settings.

#### Acceptance criteria

- Product and operations approve workload assumptions: users, estates, document count, storage growth, file sizes, concurrent uploads/downloads, searches, reports, and background jobs.
- Measurable targets exist for p50/p95/p99 latency, throughput, error rate, queue age, search freshness, and maximum upload completion time.
- Load, stress, soak, and large-file tests use production-like data and the same artifact/configuration intended for production.
- Capacity headroom, scaling triggers, storage thresholds, database connections, worker concurrency, search sizing, and bandwidth needs are documented.
- The system recovers after dependency restarts, worker loss, disk pressure simulations, and burst traffic without corrupting data.
- Results meet targets or have approved mitigations and launch limits.

#### Verify

- Run the versioned performance suite in staging and attach raw results and dashboard snapshots.
- Compare observed p95/p99, errors, saturation, queue depth, and recovery time with approved thresholds.
- Execute a soak test for the approved duration and confirm no material memory, connection, disk, or queue leak.
- Re-run critical functional smoke tests after stress and resilience tests.

#### Depends on

- Tasks 9–11.

## Milestone 4 — Validate operations and launch safely

### Task 13: Complete end-to-end QA, accessibility, and UAT

#### Goal

Obtain evidence that the release works for intended users, roles, devices, and document-governance scenarios in a production-like environment.

#### Background

The existing PRD checklist records broad backend coverage, but manual desktop/tablet/phone smoke testing was previously blocked and the frontend currently has only a small focused test set.

#### Acceptance criteria

- Automated end-to-end tests cover login, workspace/folder creation, upload, preview/download, search, metadata, sharing, version restore, trash, legal hold, disposition, reports, audit, and administrative flows.
- Negative tests cover unauthenticated access, insufficient roles, cross-workspace access, quarantined files, disabled downloads, expired links/tokens, quota breaches, and malformed/oversized uploads.
- Supported browsers, desktop/tablet/mobile layouts, keyboard navigation, focus behavior, and agreed accessibility standard are verified.
- Business representatives complete UAT with production-like roles and representative sanitized documents.
- No open release-blocking defect remains; accepted defects have owner, severity, workaround, and target date.
- Regression evidence is linked to the exact release artifact.

#### Verify

- Run backend, frontend, and end-to-end suites against the staging release.
- Execute the role/permission matrix and core governance scenarios using separate test identities.
- Run the approved accessibility scanner plus manual keyboard/screen-reader checks on critical flows.
- Obtain named QA and business UAT sign-off in the release record.

#### Depends on

- Tasks 7–12.

### Task 14: Publish operational runbooks and support ownership

#### Goal

Enable trained operators to deploy, monitor, support, recover, and secure DocuVault without relying on undocumented developer knowledge.

#### Background

The current documentation focuses on local startup, application use, and API behavior. Production deployment, incident, recovery, and maintenance procedures are not complete.

#### Acceptance criteria

- Runbooks cover deploy, database migration, rollback, backup/restore, administrator bootstrap, secret rotation, certificate renewal, reindexing, queue recovery, disk pressure, dependency outage, malware incident, compromised account, audit export, and data retention/disposition.
- Every procedure states prerequisites, exact commands or console steps, expected results, failure branches, escalation, and evidence to retain.
- Service ownership, on-call rota, severity definitions, escalation contacts, vendor/platform dependencies, and communication templates are approved.
- Support staff receive access and training using least privilege.
- Change management, maintenance windows, incident review, patch cadence, vulnerability response, and evidence retention procedures are documented.
- Documentation matches the production topology and exact release tooling.

#### Verify

- Run tabletop exercises for dependency outage, compromised administrator, failed migration, failed backup, and object-store loss.
- Have an operator who did not author each critical runbook execute it in staging.
- Record corrections, approvals, and training attendance.

#### Depends on

- Tasks 9–13.

### Task 15: Rehearse deployment and rollback in production-like staging

#### Goal

Prove the complete release procedure, including rollback and recovery, before any production data or users are exposed.

#### Background

Production readiness depends on the interaction of immutable artifacts, secrets, migrations, probes, alerts, backups, and operator procedures—not on component checks alone.

#### Acceptance criteria

- Staging matches production topology, ingress, security controls, resource classes, and configuration shape closely enough for a valid rehearsal.
- The exact release artifact is deployed through the documented pipeline after a verified backup.
- Migration, startup, smoke, UAT subset, observability, alert, and backup checks pass.
- Rollback is rehearsed under the expected failure scenarios and completes within the approved recovery window.
- The deployment records artifact digests, configuration version, migration revision, operator, timestamps, approvals, and verification evidence.
- All rehearsal issues are resolved and the runbook is updated before G4 approval.

#### Verify

- Execute the deployment runbook from start to finish in staging using the release artifact.
- Trigger the rollback decision point, restore the prior compatible version or execute the forward-fix procedure, and run data-integrity and core-flow checks.
- Compare actual timings with the maintenance, RTO, and rollback budgets.
- Obtain engineering, operations, security, QA, and business sign-off for G4.

#### Depends on

- Tasks 13 and 14.

### Task 16: Conduct go/no-go review and controlled production launch

#### Goal

Deploy only the approved release, limit blast radius, verify success quickly, and retain a clear rollback path throughout the launch window.

#### Background

This is the final production action. Completion of earlier tasks does not authorize launch without an explicit G5 decision.

#### Acceptance criteria

- The go/no-go meeting confirms G1–G4 evidence, open-risk acceptance, staffing, communications, backups, rollback authority, and maintenance window.
- The production backup and pre-deployment health checks pass immediately before change execution.
- The exact staged artifact digests and reviewed configuration are deployed through the approved pipeline.
- Rollout is canary, phased, or otherwise bounded where the platform permits, with explicit pause and rollback thresholds.
- Post-deployment checks cover health, migration revision, login, permissions, upload, preview/download, search, background processing, audit, metrics, alerts, and backups.
- The heightened-monitoring window completes without breaching launch criteria, and the release is formally closed or rolled back.

#### Verify

- Record named go/no-go approvals and the final artifact/configuration identifiers.
- Execute the production runbook and capture automated deployment and smoke-test output.
- Compare live SLOs, errors, queue depth, resource saturation, and support contacts with the defined thresholds throughout the monitoring window.
- Record the final decision, any incidents, follow-up actions, and the next scheduled restore/operational review.

#### Depends on

- Task 15 and explicit G5 approval.

## Definition of production ready

DocuVault is production ready only when:

- All 16 tasks are complete and linked evidence is attached to the release record.
- Required CI is green on the immutable release commit and artifact.
- There are no unresolved release-blocking security, data-loss, reliability, or functional defects.
- A full backup restore and a deployment rollback have been successfully rehearsed.
- SLOs, dashboards, alerts, runbooks, ownership, and on-call coverage are active.
- QA, business, engineering, security, and operations have provided named approval.
- The production launch uses the same artifact proven in staging and meets the defined monitoring-window success criteria.
