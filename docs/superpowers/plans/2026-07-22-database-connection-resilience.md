# Database Connection Resilience Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Stop Celery from leaking PostgreSQL transactions across event loops, raise PostgreSQL's connection limit to 500 with an abandoned-transaction timeout, and prevent Estate Reports from preloading every tab concurrently.

**Architecture:** API requests keep the existing pooled async engine. Celery tasks use a dedicated `NullPool` engine so every `asyncio.run()` invocation owns and closes its connection on the same event loop. Estate Reports loads its dashboard plus visible tab, caches successful tab loads, and retries failed or manually refreshed tabs.

**Tech Stack:** Python 3.11, FastAPI, SQLAlchemy asyncio/asyncpg, Celery, PostgreSQL 16, React 18, TypeScript, Vitest, Docker Compose.

## Global Constraints

- Preserve all pre-existing uncommitted tunnel, Nginx, deployment, and hardening changes.
- PostgreSQL must run with `max_connections=500`.
- PostgreSQL must run with `idle_in_transaction_session_timeout=900000` milliseconds.
- Do not recreate or remove the PostgreSQL data volume.
- Use test-first red/green cycles for Python and TypeScript behavior changes.
- Do not mask database exhaustion by converting server failures into successful empty responses.

---

### Task 1: Isolate Celery database connections by event loop

**Files:**
- Create: `backend/app/tasks/db.py`
- Create: `backend/tests/test_task_database.py`
- Modify: `backend/app/tasks/files.py`
- Modify: `backend/app/tasks/audit.py`
- Test: `backend/tests/test_task_database.py`
- Test: `backend/tests/test_task_recovery.py`

**Interfaces:**
- Produces: `task_engine: AsyncEngine` configured with `sqlalchemy.pool.NullPool`.
- Produces: `task_session_maker: async_sessionmaker[AsyncSession]` for all Celery task database contexts.
- Consumes: `settings.DATABASE_URL`.

- [ ] **Step 1: Write failing engine-isolation tests**

Add tests asserting `task_engine.pool` is `NullPool`, the API engine remains pooled, and the files/audit task modules reference `task_session_maker` rather than the API factory.

- [ ] **Step 2: Run the isolation tests and verify RED**

Run: `pytest -q backend/tests/test_task_database.py`

Expected: FAIL because `app.tasks.db` does not exist.

- [ ] **Step 3: Implement the Celery-specific session module and imports**

Create a task-only async engine with `poolclass=NullPool` and `pool_pre_ping=True`. Replace `async_session_maker` imports/usages in `files.py` and `audit.py` with `task_session_maker`.

- [ ] **Step 4: Run isolation tests and verify GREEN**

Run: `pytest -q backend/tests/test_task_database.py`

Expected: all tests pass.

- [ ] **Step 5: Write a failing no-idle-transaction scan test**

Extend `test_task_recovery.py` with a scan callback that records `db_session.in_transaction()` when external object scanning starts and asserts it is false.

- [ ] **Step 6: Run the scan regression and verify RED**

Run: `pytest -q backend/tests/test_task_recovery.py -k external_scan`

Expected: FAIL because the current post-commit refresh opens an implicit transaction before external I/O.

- [ ] **Step 7: Remove the implicit pre-scan transaction**

Use the explicitly assigned `virus_scan_at` claim timestamp after commit and do not refresh the entity before calling `_scan_storage_object`.

- [ ] **Step 8: Run task tests and verify GREEN**

Run: `pytest -q backend/tests/test_task_database.py backend/tests/test_task_recovery.py`

Expected: all tests pass.

### Task 2: Configure PostgreSQL capacity and abandoned-transaction cleanup

**Files:**
- Create: `backend/tests/test_compose_database_config.py`
- Modify: `docker-compose.yml`
- Test: `backend/tests/test_compose_database_config.py`

**Interfaces:**
- Produces: Compose PostgreSQL command containing `max_connections=500` and `idle_in_transaction_session_timeout=900000`.

- [ ] **Step 1: Write the failing Compose configuration test**

Load the repository Compose YAML and assert the PostgreSQL command includes both exact server parameters.

- [ ] **Step 2: Run the configuration test and verify RED**

Run: `pytest -q backend/tests/test_compose_database_config.py`

Expected: FAIL because the PostgreSQL service has no server command override.

- [ ] **Step 3: Add PostgreSQL server arguments**

Add a list-form `command` to the existing PostgreSQL service without changing its image, environment, health check, or volume.

- [ ] **Step 4: Run configuration validation and verify GREEN**

Run: `pytest -q backend/tests/test_compose_database_config.py && docker compose config --quiet`

Expected: test passes and Compose exits 0.

### Task 3: Lazy-load Estate Reports tabs

**Files:**
- Create: `frontend/src/pages/EstateReports.test.tsx`
- Modify: `frontend/src/pages/EstateReports.tsx`
- Test: `frontend/src/pages/EstateReports.test.tsx`

**Interfaces:**
- Consumes: the existing `reportsApi` estate report methods.
- Produces: initial requests limited to `estateDashboard()` and `estateFileStatus(params)`.
- Produces: one on-demand request for each first-opened detail tab and cached successful results thereafter.
- Produces: Refresh behavior that reloads the dashboard and active report.

- [ ] **Step 1: Write failing initial-load and tab-load tests**

Mock `reportsApi` and assert initial render calls dashboard/File Register only. Click Exceptions and assert only `estateExceptions` is newly called. Revisit Exceptions and assert it is not fetched again.

- [ ] **Step 2: Run frontend tests and verify RED**

Run: `npm test -- --run src/pages/EstateReports.test.tsx`

Expected: FAIL because initial render currently calls all ten report APIs.

- [ ] **Step 3: Implement keyed report loading and successful-load caching**

Replace the all-report `Promise.all()` block with dashboard loading plus a keyed `loadReport(reportKey, force)` callback. Trigger the active tab through an effect, omit API work for Exports, and keep File Register filter reload behavior.

- [ ] **Step 4: Add and verify Refresh behavior**

Assert Refresh reloads dashboard and the active Exceptions report. Ensure failed loads are not cached so clicking/refreshing retries them.

- [ ] **Step 5: Run component tests and verify GREEN**

Run: `npm test -- --run src/pages/EstateReports.test.tsx`

Expected: all tests pass.

### Task 4: Verify and deploy the remediation

**Files:**
- Verify only: all files changed above plus the existing working-tree deployment configuration.

**Interfaces:**
- Consumes: built API/Celery and frontend images plus the existing `docvault` Compose project and data volume.
- Produces: live PostgreSQL settings, stable Celery task execution, released leaked connections, and a healthy Estate Reports backend.

- [ ] **Step 1: Run backend regression suites**

Run: `pytest -q backend/tests/test_task_database.py backend/tests/test_task_recovery.py backend/tests/test_compose_database_config.py backend/tests/test_reports.py`

Expected: all tests pass.

- [ ] **Step 2: Run frontend test suite and production build**

Run: `npm test -- --run && npm run build`

Expected: all tests pass and Vite production build exits 0.

- [ ] **Step 3: Review diff scope and syntax**

Run: `git diff --check` and inspect `git diff` for only intended overlap with the pre-existing `docker-compose.yml` modification.

Expected: no whitespace errors and no unrelated edits introduced.

- [ ] **Step 4: Build affected images**

Run: `docker compose build api celery frontend`

Expected: all images build successfully.

- [ ] **Step 5: Recreate PostgreSQL without removing its volume**

Run: `docker compose up -d --no-deps --force-recreate postgres`

Expected: PostgreSQL becomes healthy with the existing named volume mounted.

- [ ] **Step 6: Recreate API, Celery, beat, and frontend**

Run: `docker compose up -d --no-deps --force-recreate api celery celery-beat frontend`

Expected: all affected services start and API becomes healthy.

- [ ] **Step 7: Verify live PostgreSQL settings and connection recovery**

Run `SHOW max_connections`, `SHOW idle_in_transaction_session_timeout`, and grouped `pg_stat_activity` queries through the PostgreSQL container.

Expected: values are `500` and `15min`; Celery no longer owns dozens of idle-in-transaction sessions.

- [ ] **Step 8: Exercise periodic tasks across fresh event loops**

Dispatch both reconciliation tasks multiple times, inspect Celery logs for successful completion, and query connection state again.

Expected: no `Event loop is closed`, `attached to a different loop`, or `TooManyConnectionsError`; connection counts remain bounded.

- [ ] **Step 9: Verify HTTP health and Estate Reports regression coverage**

Run local `/health` and `/ready` requests and retain the authenticated report endpoint verification from `test_reports.py` if no terminal-accessible production token exists.

Expected: health endpoints return 200/ready and Estate Reports endpoint tests pass.
