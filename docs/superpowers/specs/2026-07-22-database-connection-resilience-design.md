# Database Connection Resilience Design

## Problem

DocVault's Celery worker imports the API's module-global asynchronous SQLAlchemy engine and invokes database coroutines through a new `asyncio.run()` event loop for every synchronous Celery task. Pooled asyncpg connections survive beyond the loop that created them. Later tasks attempt to reuse those connections from another loop, fail during transaction cleanup, and leave PostgreSQL sessions idle in transaction. The worker accumulated 94 leaked sessions and exhausted PostgreSQL's 100-connection limit. The Estate Reports page exposed the exhaustion because it submitted ten database-backed requests at once.

## Accepted approach

Use a Celery-specific asynchronous session factory backed by SQLAlchemy `NullPool`. Each task invocation will open a connection on its current event loop and close that connection before `asyncio.run()` closes the loop. The API retains its bounded pooled engine because its process uses one persistent event loop.

Configure PostgreSQL with `max_connections=500` as requested and an `idle_in_transaction_session_timeout` of 15 minutes. The timeout is a defensive backstop, not the primary leak fix. Fifteen minutes is short enough to reclaim abandoned sessions while allowing existing file-processing work that may legitimately pause between database operations.

Change Estate Reports to load the executive dashboard and initially visible File Register on entry, then fetch each detailed report when its tab is selected. Cache successfully loaded tabs for the life of the page. Refresh reloads the dashboard and active report only. A failed tab request remains retryable and does not discard previously loaded report data.

## Alternatives considered

1. Keep a persistent asyncio event loop in every Celery child and retain pooling. This preserves connection reuse but adds lifecycle, fork-safety, task-cancellation, and worker-shutdown complexity.
2. Raise PostgreSQL's connection limit and restart Celery without changing task database access. This restores service temporarily but allows the worker to leak until the new 500-session ceiling is reached.
3. Serialize all Estate Reports requests while still preloading every tab. This reduces the instantaneous request burst but wastes database work for tabs the user never opens and does not correct the Celery leak.

The accepted `NullPool` plus lazy-loading approach has the smallest runtime surface and directly removes both the leak and the unnecessary request burst.

## Components

### Celery database boundary

Add a focused task database module that owns a `NullPool` async engine and `async_sessionmaker`. All Celery task modules that use asynchronous database sessions import this factory instead of the API session factory. API dependencies and readiness probes continue using the pooled API engine.

The malware scan task must not keep an implicit transaction open while performing an external object scan. Its database claim is committed before the scan begins, and no refresh query will start another transaction until scan processing finishes.

### PostgreSQL runtime configuration

The Compose PostgreSQL service starts the server with:

- `max_connections=500`
- `idle_in_transaction_session_timeout=900000` milliseconds

The existing data volume and database contents are unchanged. Recreating the PostgreSQL container applies server arguments without recreating the volume.

### Estate Reports request flow

Map every report tab to one API loader and state setter. The page tracks which report keys have loaded successfully. On initial render it requests the dashboard and File Register. Selecting an unloaded tab requests that report once; selecting an already loaded tab uses cached data. Filter changes reload only File Register because those filters are currently supported only by that endpoint.

The Exports tab performs no data request. Manual refresh always retries the active report and dashboard.

## Error handling

Celery task connection failures continue to fail their task so Celery records and retries them according to the task policy; the unpooled factory ensures failed contexts do not remain in a reusable pool. PostgreSQL terminates any genuinely abandoned idle transaction after 15 minutes.

Estate Reports shows the existing error toast when dashboard or active-tab loading fails. Failed tabs are not marked loaded, allowing a later selection or Refresh action to retry them.

## Testing

Backend tests will assert that the Celery session engine uses `NullPool` while the API engine remains pooled, and that task modules use the Celery-specific session factory. A task regression test will run a database coroutine through separate `asyncio.run()` calls to demonstrate that connections are not reused across event loops.

Frontend tests will assert the report-loader mapping and page behavior: initial loading calls only dashboard and File Register, selecting Exceptions calls only that endpoint, revisiting a loaded tab does not refetch it, and Refresh refetches the dashboard and active tab.

Compose configuration validation will assert the effective PostgreSQL command includes both requested server settings. Verification will include backend tests, frontend tests and build, Compose config validation, container rebuild/recreation, PostgreSQL `SHOW` checks, live connection-state inspection, and authenticated endpoint verification when an existing browser token is not available through the terminal.

## Deployment and recovery

Build updated API/Celery and frontend images. Recreate PostgreSQL to apply its server settings, then recreate Celery and frontend. Restarting Celery releases the 94 worker-owned leaked sessions immediately. After deployment, confirm the connection count remains stable across multiple five-minute reconciliation cycles and that no new event-loop mismatch appears in Celery logs.
