# DocuVault Production Release Record

## Release identity

- Candidate: `0.1.0-rc.1`
- Branch: `production-readiness`
- Source baseline: `9c0e6648effb013fdcd75358dc887539628d2678`
- Release-scope commit: `8ca0612` (`feat: establish production release candidate`)
- Worktree-preparation commit: `c585c9a` (`chore: ignore local worktrees`)
- Status: Technical preparation in progress; production deployment is not approved.

## Approved release scope

The user authorized all tracked and untracked changes present on the
`prd-missing-features` working tree on 2026-07-12 to be preserved in the
`production-readiness` release candidate. The release-scope commit contains:

- Estate digitisation capture, reporting, and business RBAC changes.
- User, permission, audit, search, file, workspace, and reporting updates.
- Frontend navigation, administration, home, estate, PDF action, and design updates.
- Alembic revisions `023_add_estate_files` and `024_add_business_rbac`.
- Backend and frontend tests associated with those changes.
- Product, design, RBAC, and production-readiness documentation.

Changes after `8ca0612` are production-readiness changes and require the same
CI, review, and evidence gates as the release scope.

## Intentional deferrals

The following items remain explicitly deferred, as recorded in
`docs/prd-acceptance-checklist.md`:

- Native desktop two-way sync and background filesystem reconciliation.
- Office conversion, rich PDF controls, annotations, and watermarked previews.
- Link sharing separate from upload-request links.
- Drive shortcuts, naming suggestions, file locking/check-out, and drag-to-reorganize.
- AI metadata suggestions and advanced records-classification taxonomy.

## Clean baseline evidence

Verified in the isolated worktree on 2026-07-12:

- Backend: `174 passed, 1 skipped` in 277.25 seconds.
- Frontend: `11 passed` across three Vitest files.
- Frontend production build: passed; one JavaScript chunk exceeded 500 kB.
- Alembic: one head, `024_add_business_rbac`.
- Compose: `docker compose config --quiet` passed.
- Frontend dependency install: six audit findings reported (`1 low`, `2 moderate`,
  `2 high`, `1 critical`); remediation and risk review are required by Gate G2.
- Backend test run emitted 3,533 warnings, primarily timezone/deprecation warnings;
  the temporary baseline and release-blocking warning policy are documented in
  `docs/production-readiness/ci-warning-policy.md`.

## CI release-gate evidence

- Workflow definition exists: `.github/workflows/release-gates.yml`
- Aggregate check: `Release gate`.
- Successful release-commit run: [GitHub Actions run 29207292212](https://github.com/Sourceofjoy-gci/DocVault/actions/runs/29207292212)
  on commit `d8fb7760149812aef92d2c9ea9a3726572b940d2`.
- Remote results: backend, frontend, migration graph, Compose configuration,
  production image builds, and aggregate release gate all passed.
- Immutable-artifact gate: [GitHub Actions run 29211238697](https://github.com/Sourceofjoy-gci/DocVault/actions/runs/29211238697)
  passed on commit `e6406756d27fbe06368a2ba35f4e6c373ee838d8`.
  It built the application images once, generated SBOMs, found no blocking
  HIGH/CRITICAL image vulnerabilities, published immutable GHCR digests, and
  verified identical staging and production promotion inputs.
- Branch protection confirmation: Accepted process exception. GitHub returned
  HTTP 403 because
  branch protection is unavailable for this private repository on its current
  plan. The user authorized continuing on 2026-07-12. Until an account-plan
  upgrade makes enforcement available, every release requires a linked,
  successful `Release gate` run for the exact candidate commit and a manual
  reviewer confirmation before deployment.

## Known launch blockers

- CI passes, but branch-protection enforcement is covered by a temporary,
  explicitly accepted manual release-control exception.
- The approved secret manager, production certificates, and least-privilege
  service accounts are not yet provisioned; staging secret-rotation evidence is
  still required before deployment approval.
- Backup and restore workers are placeholders and do not create restorable data.
- Readiness, application metrics, dashboards, and alerts are incomplete.
- The repository security findings are code-dispositioned in
  `docs/production-readiness/security-assurance.md`; exact-commit CI security
  evidence and the staging EICAR workflow remain required before deployment.
- Staging, recovery, rollback, performance, UAT, and production rehearsals remain outstanding.

## Target environment and change window

- Hosting platform: Pending operations decision.
- Production domain and certificate authority: Pending operations decision.
- Secret manager: Pending security/operations decision.
- Staging environment: Pending provisioning.
- Maintenance window: Pending business and operations approval.
- Launch date: Not scheduled.

## Required ownership and approvals

Gate G1 is not approved until each role has a named owner and recorded decision.

| Role | Named owner | Decision | Date |
|---|---|---|---|
| Product owner | Pending | Pending | — |
| Business owner | Pending | Pending | — |
| Engineering owner | Pending | Pending | — |
| Security owner | Pending | Pending | — |
| Operations owner | Pending | Pending | — |
| QA/UAT owner | Pending | Pending | — |

## Launch success criteria

- All release gates G1 through G4 have signed evidence before G5 begins.
- The exact staging-approved image digests are used in production.
- Migrations, probes, login, permissions, upload, preview/download, search,
  background work, audit, monitoring, alerting, and backups pass post-deploy checks.
- No rollback threshold is breached during the heightened-monitoring window.
- Any unresolved risk has a named accepting owner, reason, mitigation, and expiry.
