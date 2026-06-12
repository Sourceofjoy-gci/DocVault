# DocuVault PRD Missing Features Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement the DocuVault Google Drive-style PRD v3 features that are missing, broken, or backend-only in the current application.

**Architecture:** Build the missing work in dependency order: stabilize existing visible shells first, then expose existing backend modules in the UI, then add new backend capabilities, then add enterprise/admin/mobile/sync features. Every production behavior change is test-first: add the backend or frontend test, watch it fail, implement the minimal code, then run the focused tests plus the relevant build/smoke checks.

**Tech Stack:** FastAPI, SQLAlchemy async, Alembic, PostgreSQL, MinIO, Redis/Celery, OpenSearch, React, TypeScript, Vite, TanStack Query, Docker Compose.

---

## Execution Rules

- [ ] Before each task, inspect the named files and confirm no user changes will be overwritten.
- [ ] For backend behavior, write or extend tests under `backend/tests/` first and run the exact focused pytest command before changing production code.
- [ ] For frontend behavior, add component/API coverage if a test harness is introduced; otherwise run `npm run build` and complete manual browser smoke checks through Docker.
- [ ] After each task, run the focused backend tests, frontend build when touched, and a Docker smoke test for the affected flow.
- [ ] Commit after each completed task group with a focused message.

## Phase 0: Baseline And Safety Net

### Task 0.1: Capture Current Runtime Contract

**Files:**
- Read: `DocuVault_Google_Drive_Style_PRD_v3.md`
- Read: `backend/app/api/v1/*.py`
- Read: `frontend/src/App.tsx`
- Read: `frontend/src/api/client.ts`
- Create: `docs/prd-coverage-matrix.md`

- [x] List every PRD feature from FR-001 through FR-080 in `docs/prd-coverage-matrix.md`.
- [x] Mark each feature as `deployed`, `partial`, `backend-only`, `frontend-shell`, or `missing`.
- [x] Add the route, API module, model, and frontend page/component responsible for each deployed or partial feature.
- [x] Run: `docker compose ps`
- [x] Run: `docker compose exec api pytest -q`
- [x] Run: `npm.cmd run build` from `frontend/` outside the sandbox because Vite config loading needs parent-directory reads.

### Task 0.2: Add Frontend Test Harness

**Files:**
- Modify: `frontend/package.json`
- Create: `frontend/src/test/setup.ts`
- Create: `frontend/src/pages/__tests__/Files.test.tsx`
- Create: `frontend/src/pages/__tests__/Starred.test.tsx`

- [ ] Add Vitest, Testing Library, jsdom, and user-event as dev dependencies.
- [ ] Add scripts: `test`, `test:run`.
- [ ] Write a failing smoke test that renders the protected Files page with mocked APIs and verifies the toolbar, folder tree, and file list entry points exist.
- [ ] Write a failing test for Starred that expects a backend-backed list and an unstar action.
- [ ] Run: `docker compose exec frontend npm run test:run`
- [ ] Implement only the test harness setup needed for tests to execute.
- [ ] Run: `docker compose exec frontend npm run test:run`

## Phase 1: Fix Visible Broken And Deferred Features

### Task 1.1: Implement Starred Files

**PRD Coverage:** 9.6, FR-012, FR-015.

**Files:**
- Create migration: `backend/alembic/versions/006_add_file_stars.py`
- Modify: `backend/app/models/file_record.py` or create `backend/app/models/file_star.py`
- Modify: `backend/app/models/__init__.py`
- Modify: `backend/app/api/v1/files.py`
- Modify: `frontend/src/api/client.ts`
- Modify: `frontend/src/pages/Starred.tsx`
- Modify: `frontend/src/components/FileList.tsx`
- Test: `backend/tests/test_file.py`
- Test: `frontend/src/pages/__tests__/Starred.test.tsx`

- [x] Write backend tests for `POST /api/v1/files/{id}/star`, `DELETE /api/v1/files/{id}/star`, and `GET /api/v1/files/starred`.
- [x] Verify the tests fail because the routes and persistence do not exist.
- [x] Add persistent per-user file stars.
- [x] Add backend routes before the dynamic `/{file_id}` route so `/starred` is not parsed as a UUID.
- [x] Update frontend API methods and the Starred page to use the real endpoints.
- [x] Add star toggles to file rows/cards.
- [x] Run: `docker compose run --rm api pytest tests/test_file.py -q`
- [ ] Run: `docker compose exec frontend npm run test:run`
- [x] Run: `npm.cmd run build` from `frontend/` outside the sandbox because no frontend compose service exists.

### Task 1.2: Wire Preview Pane Into My Files

**PRD Coverage:** FR-019, FR-020, FR-021, FR-027.

**Files:**
- Modify: `frontend/src/pages/Files.tsx`
- Modify: `frontend/src/components/PreviewPane.tsx`
- Modify: `backend/app/api/v1/files.py`
- Test: `backend/tests/test_file.py`
- Test: `frontend/src/pages/__tests__/Files.test.tsx`

- [ ] Write a frontend test that clicking a file in My Files opens `PreviewPane`.
- [x] Write backend tests that preview supports image and PDF files and rejects unsupported types with a clear response.
- [ ] Verify tests fail for the My Files click behavior and any missing backend contract details.
- [x] Replace the `Preview pane deferred` no-op with selected file state in `Files.tsx`.
- [x] Make `PreviewPane` request preview URLs through the API and render loading/error states.
- [x] Remove or disable the Activity tab until Task 4.4 provides an activity API.
- [x] Run focused backend tests and frontend build. Frontend unit tests remain blocked by Task 0.2.

### Task 1.3: Replace Move Placeholders With Move Dialog

**PRD Coverage:** FR-012, FR-013, FR-015.

**Files:**
- Create: `frontend/src/components/MoveDialog.tsx`
- Modify: `frontend/src/pages/Files.tsx`
- Modify: `frontend/src/hooks/useFiles.ts`
- Test: `frontend/src/pages/__tests__/Files.test.tsx`

- [ ] Write a frontend test that selecting Move opens a folder picker and calls the file/folder move API.
- [ ] Verify the test fails because the UI currently shows only a toast.
- [x] Build `MoveDialog` using existing `FolderTree`/workspace APIs.
- [x] Wire file and folder context menu Move actions to the dialog.
- [x] Run frontend build. Frontend unit tests remain blocked by Task 0.2.

### Task 1.4: Complete Trash Behavior

**PRD Coverage:** 9.7, FR-012, FR-015.

**Files:**
- Modify: `backend/app/api/v1/files.py`
- Modify: `backend/app/api/v1/folders.py`
- Modify: `frontend/src/pages/Trash.tsx`
- Modify: `frontend/src/api/client.ts`
- Test: `backend/tests/test_file.py`
- Test: `backend/tests/test_folder.py`

- [x] Write tests for file restore, folder restore, and permanent delete/empty trash.
- [x] Verify permanent delete tests fail because current delete is soft-delete only.
- [x] Add explicit permanent delete endpoints guarded by permissions and legal hold checks.
- [x] Update Trash page to show files and folders, restore selected items, and empty trash through permanent delete endpoints.
- [x] Run focused backend tests and frontend build. Docker: `37 passed, 3 warnings` for `tests/test_file.py tests/test_folder.py`; frontend: `npm.cmd run build`.

## Phase 2: Deploy Backend-Only Modules Into The App UI

### Task 2.1: Sharing Dialog And Permission Review

**PRD Coverage:** FR-034, FR-035, FR-037, FR-062.

**Files:**
- Modify: `backend/app/api/v1/permissions.py`
- Modify: `backend/app/api/v1/users.py`
- Modify: `frontend/src/api/client.ts`
- Create: `frontend/src/components/ShareDialog.tsx`
- Create: `frontend/src/components/PermissionsPanel.tsx`
- Modify: `frontend/src/pages/Files.tsx`
- Test: `backend/tests/test_permissions.py`

- [x] Write backend tests for listing users, granting user permission, granting group permission, updating permission level, and revoking permission.
- [x] Verify tests fail for any missing list/search helper routes.
- [x] Add backend helpers needed by the dialog without weakening permission checks.
- [x] Add Share action to files and folders.
- [x] Build a dialog with user/group picker, permission level selector, existing grants, and revoke/update controls.
- [x] Add an explicit permission review panel for managers.
- [x] Run permission tests and frontend build. Docker: `9 passed, 3 warnings` for `tests/test_permissions.py`; frontend: `npm.cmd run build`.

### Task 2.2: Group Management UI

**PRD Coverage:** 16.1, FR-034, FR-060.

**Files:**
- Modify: `backend/app/api/v1/permissions.py`
- Create: `frontend/src/pages/AdminGroups.tsx`
- Modify: `frontend/src/App.tsx`
- Modify: `frontend/src/components/Layout.tsx`
- Test: `backend/tests/test_permissions.py`

- [x] Write backend tests for listing groups, listing group members, removing group members, and deleting groups.
- [x] Verify tests fail where routes are missing.
- [x] Add the missing group management routes.
- [x] Add an admin-only Groups page.
- [x] Run backend tests and frontend build. Docker: `10 passed, 3 warnings` for `tests/test_permissions.py`; frontend: `npm.cmd run build`.

### Task 2.3: Metadata And Tags UI

**PRD Coverage:** FR-046, FR-047, FR-048, FR-049, FR-050.

**Files:**
- Modify: `backend/app/api/v1/metadata.py`
- Modify: `backend/app/api/v1/tags.py`
- Modify: `frontend/src/api/client.ts`
- Create: `frontend/src/components/MetadataPanel.tsx`
- Create: `frontend/src/components/TagEditor.tsx`
- Create: `frontend/src/pages/AdminMetadata.tsx`
- Modify: `frontend/src/components/PreviewPane.tsx`
- Test: `backend/tests/test_metadata.py`
- Test: `backend/tests/test_tags.py`

- [x] Write tests for required metadata enforcement and validation rules.
- [x] Verify tests fail because upload/update does not enforce required metadata yet.
- [x] Add metadata field management UI for admins/workspace managers.
- [x] Add file metadata editing in the preview/details pane.
- [x] Add tag creation, assignment, removal, and display.
- [x] Enforce required metadata at upload and edit boundaries.
- [x] Run metadata/tag tests and frontend build. Docker: `21 passed, 3 warnings` for `tests/test_metadata.py tests/test_tags.py tests/test_file.py`; frontend: `npm.cmd run build`.

### Task 2.4: Governance UI

**PRD Coverage:** FR-053, FR-054, FR-055.

**Files:**
- Modify: `backend/app/api/v1/governance.py`
- Create: `frontend/src/pages/AdminGovernance.tsx`
- Create: `frontend/src/components/LegalHoldPanel.tsx`
- Modify: `frontend/src/components/PreviewPane.tsx`
- Test: `backend/tests/test_governance.py`

- [x] Write tests for retention category CRUD, legal hold placement, legal hold release, and delete blocking under legal hold.
- [x] Verify tests fail for any missing lifecycle/listing behavior.
- [x] Add governance admin page.
- [x] Add per-file legal hold panel.
- [x] Run governance tests and frontend build. Docker: `19 passed, 3 warnings` for `tests/test_governance.py tests/test_file.py`; frontend: `npm.cmd run build`.

## Phase 3: Upload And Ingestion Completion

### Task 3.1: Upload Queue, Validation, And Root Upload UX

**PRD Coverage:** FR-001, FR-002, FR-005, FR-006.

**Files:**
- Modify: `backend/app/api/v1/files.py`
- Modify: `frontend/src/pages/Files.tsx`
- Modify: `frontend/src/components/UploadDropzone.tsx`
- Modify: `frontend/src/components/Toolbar.tsx`
- Test: `backend/tests/test_file.py`

- [x] Write tests for max file size, blocked MIME types, duplicate detection, and permission failures.
- [x] Verify tests fail for missing validation rules.
- [x] Add configurable upload validation responses.
- [x] Replace transient progress with a persistent upload queue panel showing pending, uploading, complete, failed, and retry states.
- [x] Decide and implement root upload behavior: root uploads transparently create/reuse an `Uploads` folder in the active workspace.
- [x] Run focused tests and frontend build. Docker: `23 passed, 3 warnings` for `tests/test_file.py tests/test_metadata.py`; frontend: `npm.cmd run build`. Browser smoke was attempted but blocked before app interaction by the local Playwright/node_repl kernel failure (`windows sandbox failed: spawn setup refresh`).

### Task 3.2: Folder Upload

**PRD Coverage:** FR-003.

**Files:**
- Modify: `frontend/src/components/Toolbar.tsx`
- Modify: `frontend/src/pages/Files.tsx`
- Modify: `backend/app/api/v1/folders.py`
- Modify: `backend/app/api/v1/files.py`
- Test: `backend/tests/test_folder.py`
- Test: `backend/tests/test_file.py`

- [x] Write backend tests for creating nested folders and uploading files into the created hierarchy.
- [x] Verify tests fail if nested upload helpers do not exist.
- [x] Add frontend folder picker input using `webkitdirectory`.
- [x] Preserve relative paths and create missing folders before file upload.
- [x] Run backend tests and frontend build. Docker: `42 passed, 3 warnings` for `tests/test_folder.py tests/test_file.py`; frontend: `npm.cmd run build`.

### Task 3.3: Resumable Chunked Upload

**PRD Coverage:** FR-004.

**Files:**
- Create: `backend/app/models/upload_session.py`
- Create migration: `backend/alembic/versions/007_add_upload_sessions.py`
- Create: `backend/app/api/v1/uploads.py`
- Modify: `backend/app/api/v1/__init__.py`
- Modify: `frontend/src/api/client.ts`
- Modify: `frontend/src/hooks/useFiles.ts`
- Test: `backend/tests/test_upload_sessions.py`

- [x] Write tests for creating an upload session, uploading chunks, resuming an interrupted upload, completing the upload, and rejecting missing chunks.
- [x] Verify tests fail because upload sessions do not exist.
- [x] Add upload session model and API.
- [x] Assemble completed chunks into MinIO and create the FileRecord/FileVersion atomically.
- [x] Update frontend uploads above the configured threshold to use chunked upload.
- [x] Run upload session tests, file tests, and frontend build. Docker: `24 passed, 3 warnings` for `tests/test_upload_sessions.py tests/test_file.py`; frontend: `npm.cmd run build`.

### Task 3.4: Upload Request Links

**PRD Coverage:** FR-008.

**Files:**
- Create: `backend/app/models/upload_request.py`
- Create migration: `backend/alembic/versions/008_add_upload_requests.py`
- Create: `backend/app/api/v1/upload_requests.py`
- Modify: `backend/app/api/v1/__init__.py`
- Create: `frontend/src/pages/UploadRequest.tsx`
- Create: `frontend/src/components/UploadRequestDialog.tsx`
- Test: `backend/tests/test_upload_requests.py`

- [x] Write tests for creating expiring upload links, anonymous upload through a token, max use count, and disabling a link.
- [x] Verify tests fail because upload request models/routes do not exist.
- [x] Add tokenized upload request API.
- [x] Add public upload page outside ProtectedRoute.
- [x] Add manager dialog to create and revoke request links.
- [x] Run tests and frontend build. Docker: `24 passed, 3 warnings` for `tests/test_upload_requests.py tests/test_file.py`; frontend: `npm.cmd run build`.

### Task 3.5: ZIP Upload Handling

**PRD Coverage:** FR-010.

**Files:**
- Modify: `backend/app/tasks/files.py`
- Create: `backend/app/services/zip_import.py`
- Modify: `backend/app/api/v1/files.py`
- Test: `backend/tests/test_zip_upload.py`

- [x] Write tests for ZIP upload as single file and ZIP extraction as folder hierarchy.
- [x] Verify tests fail for extraction mode.
- [x] Add safe ZIP extraction with path traversal protection and size limits.
- [x] Add frontend upload option: keep ZIP or extract.
- [x] Run ZIP tests and frontend build. Docker: `24 passed, 3 warnings` for `tests/test_zip_upload.py tests/test_file.py`; frontend: `npm.cmd run build`.

## Phase 4: Search, OCR, Activity, And Collaboration

### Task 4.1: Real OpenSearch Indexing

**PRD Coverage:** FR-024, FR-025, FR-026, FR-027, FR-028.

**Files:**
- Modify: `backend/app/core/opensearch.py`
- Modify: `backend/app/tasks/files.py`
- Modify: `backend/app/api/v1/files.py`
- Modify: `backend/app/api/v1/search.py`
- Test: `backend/tests/test_search.py`

- [x] Write tests proving upload queues indexing and search returns indexed file names/tags/content.
- [x] Verify tests fail because current indexing task is placeholder.
- [x] Fix OpenSearch client compatibility if needed.
- [x] Queue indexing after upload/version restore/tag/metadata changes.
- [x] Add fallback visibility in logs without swallowing unexpected errors silently.
- [x] Run search tests and Docker search smoke test. Docker: `27 passed, 3 warnings` for `tests/test_search.py tests/test_file.py tests/test_metadata.py tests/test_tags.py`; smoke: `3 passed, 3 warnings` for `tests/test_search.py tests/test_integration.py::test_search_by_name_returns_matching_files`.

### Task 4.2: OCR Pipeline And Indexing Dashboard

**PRD Coverage:** FR-009, FR-031, FR-032.

**Files:**
- Create: `backend/app/models/indexing_job.py`
- Create migration: `backend/alembic/versions/009_add_indexing_jobs.py`
- Create: `backend/app/services/ocr.py`
- Modify: `backend/app/tasks/files.py`
- Create: `backend/app/api/v1/indexing.py`
- Create: `frontend/src/pages/AdminIndexing.tsx`
- Test: `backend/tests/test_ocr_indexing.py`

- [x] Write tests for OCR job creation, status update, failure capture, and extracted text indexing.
- [x] Verify tests fail because OCR/indexing jobs do not exist.
- [x] Add OCR service boundary so the engine can be swapped later.
- [x] Add indexing job API and admin dashboard.
- [x] Run OCR/indexing tests and frontend build. Docker: `5 passed, 3 warnings` for `tests/test_ocr_indexing.py tests/test_search.py`; frontend: `npm.cmd run build`.

### Task 4.3: Advanced And Saved Search

**PRD Coverage:** FR-029, FR-030.

**Files:**
- Create: `backend/app/models/saved_search.py`
- Create migration: `backend/alembic/versions/010_add_saved_searches.py`
- Modify: `backend/app/api/v1/search.py`
- Modify: `frontend/src/pages/Search.tsx`
- Create: `frontend/src/components/AdvancedSearchDialog.tsx`
- Test: `backend/tests/test_search.py`

- [x] Write tests for advanced filters and saved search CRUD.
- [x] Verify tests fail for saved search routes.
- [x] Add saved search model and API.
- [x] Add advanced search UI with owner, workspace, folder, tags, size, date, type, metadata filters.
- [x] Run search tests and frontend build. Docker: `4 passed, 3 warnings` for `tests/test_search.py`; frontend: `npm.cmd run build`.

### Task 4.4: Activity Feed, Comments, Mentions, Notifications

**PRD Coverage:** FR-038, FR-039, FR-040.

**Files:**
- Create: `backend/app/models/comment.py`
- Create: `backend/app/models/notification.py`
- Create migration: `backend/alembic/versions/011_add_collaboration.py`
- Create: `backend/app/api/v1/activity.py`
- Create: `backend/app/api/v1/comments.py`
- Create: `backend/app/api/v1/notifications.py`
- Modify: `backend/app/api/v1/__init__.py`
- Modify: `frontend/src/components/PreviewPane.tsx`
- Create: `frontend/src/components/CommentsPanel.tsx`
- Create: `frontend/src/components/NotificationsMenu.tsx`
- Test: `backend/tests/test_collaboration.py`

- [x] Write tests for file activity listing, comment creation, mention parsing, notification creation, notification read state, and permission filtering.
- [x] Verify tests fail because models/routes do not exist.
- [x] Add activity API backed by audit entries plus collaboration events.
- [x] Add comments and notifications APIs.
- [x] Wire PreviewPane Activity and Comments tabs.
- [x] Add notification menu in the top bar.
- [x] Run collaboration tests and frontend build. Docker: `3 passed, 3 warnings` for `tests/test_collaboration.py`; frontend: `npm.cmd run build`.

## Phase 5: Versioning And Lifecycle

### Task 5.1: Version Metadata And Version UI

**PRD Coverage:** FR-041, FR-042, FR-043.

**Files:**
- Modify: `backend/app/models/file_version.py`
- Create migration: `backend/alembic/versions/012_add_version_metadata.py`
- Modify: `backend/app/api/v1/files.py`
- Modify: `frontend/src/components/PreviewPane.tsx`
- Test: `backend/tests/test_file.py`

- [x] Write tests for version notes, uploader display, restore audit entry, and current version switching.
- [x] Verify tests fail for missing version metadata fields.
- [x] Add version metadata fields and responses.
- [x] Expand PreviewPane Versions tab with restore confirmation and current-version state.
- [x] Run file tests and frontend build. Docker: `22 passed, 3 warnings` for `tests/test_file.py`; frontend: `npm.cmd run build`.

### Task 5.2: Version Retention And File Lifecycle States

**PRD Coverage:** FR-044, FR-045.

**Files:**
- Modify: `backend/app/models/file_record.py`
- Modify: `backend/app/models/file_version.py`
- Create migration: `backend/alembic/versions/013_add_lifecycle_state.py`
- Create: `backend/app/api/v1/lifecycle.py`
- Create: `frontend/src/components/LifecyclePanel.tsx`
- Test: `backend/tests/test_lifecycle.py`

- [x] Write tests for lifecycle transitions, invalid transition rejection, version retention pruning, and permission checks.
- [x] Verify tests fail because lifecycle routes do not exist.
- [x] Add lifecycle state fields and transition API.
- [x] Add lifecycle controls in file details.
- [x] Run lifecycle tests and frontend build. Docker: `25 passed, 3 warnings` for `tests/test_lifecycle.py tests/test_file.py`; frontend: `npm.cmd run build`.

## Phase 6: Security, Audit, Malware, And Data Protection

### Task 6.1: Malware Scan And Quarantine

**PRD Coverage:** FR-064, FR-065.

**Files:**
- Modify: `backend/app/models/file_version.py`
- Modify: `backend/app/tasks/files.py`
- Modify: `backend/app/api/v1/files.py`
- Create: `backend/app/api/v1/security.py`
- Create: `frontend/src/pages/AdminSecurity.tsx`
- Test: `backend/tests/test_security.py`

- [x] Write tests for scan queued on upload, infected result blocks download/preview, quarantine listing, and admin release/delete.
- [x] Verify tests fail because scan is placeholder and not enforced.
- [x] Add scan status enforcement in download and preview.
- [x] Add quarantine API and admin UI.
- [x] Run security tests and frontend build. Docker: `31 passed, 3 warnings` for `tests/test_security.py tests/test_file.py tests/test_upload_sessions.py tests/test_upload_requests.py`; frontend: `npm.cmd run build`.

### Task 6.2: Audit Viewer And Export

**PRD Coverage:** FR-066, Reporting Requirements.

**Files:**
- Create: `backend/app/api/v1/audit.py`
- Modify: `backend/app/api/v1/__init__.py`
- Create: `frontend/src/pages/AdminAudit.tsx`
- Test: `backend/tests/test_audit.py`

- [x] Write tests for audit filtering by user, action, resource, date range, and CSV export.
- [x] Verify tests fail because audit API does not exist.
- [x] Add audit API with permission checks.
- [x] Add audit viewer and export button.
- [x] Run audit tests and frontend build. Docker: `6 passed, 3 warnings` for `tests/test_audit.py tests/test_security.py`; frontend: `npm.cmd run build`.

### Task 6.3: Ownership Transfer And Data Protection Controls

**PRD Coverage:** FR-063, FR-067.

**Files:**
- Modify: `backend/app/api/v1/files.py`
- Modify: `backend/app/api/v1/folders.py`
- Create: `backend/app/api/v1/data_protection.py`
- Create: `frontend/src/components/OwnershipTransferDialog.tsx`
- Create: `frontend/src/pages/AdminDataProtection.tsx`
- Test: `backend/tests/test_security.py`

- [x] Write tests for ownership transfer, download restriction, preview restriction, and data protection policy enforcement.
- [x] Verify tests fail for missing policy routes.
- [x] Add ownership transfer endpoints.
- [x] Add policy model/API for download/preview restrictions.
- [x] Wire UI into share/details/admin pages.
- [x] Run security tests and frontend build. Docker: `48 passed, 3 warnings` for `tests/test_security.py tests/test_file.py tests/test_folder.py`; frontend: `npm.cmd run build`.

## Phase 7: Records Management Completion

### Task 7.1: Disposition Queue, Approval, And Certificate

**PRD Coverage:** FR-056, FR-057, FR-058.

**Files:**
- Create: `backend/app/models/disposition.py`
- Create migration: `backend/alembic/versions/015_add_disposition.py`
- Create: `backend/app/api/v1/disposition.py`
- Create: `frontend/src/pages/AdminDisposition.tsx`
- Test: `backend/tests/test_disposition.py`

- [x] Write tests for retention eligibility, disposition queue generation, approval, rejection, final action, and certificate generation metadata.
- [x] Verify tests fail because disposition does not exist.
- [x] Add disposition model and API.
- [x] Add records admin queue UI.
- [x] Run disposition tests and frontend build. Docker: `8 passed, 3 warnings` for `tests/test_disposition.py tests/test_governance.py tests/test_lifecycle.py`; frontend: `npm.cmd run build`.

### Task 7.2: Barcode And QR Support

**PRD Coverage:** FR-052.

**Files:**
- Create: `backend/app/services/barcode.py`
- Modify: `backend/app/api/v1/files.py`
- Create: `frontend/src/components/BarcodePanel.tsx`
- Test: `backend/tests/test_barcode.py`

- [x] Write tests for QR generation, barcode metadata assignment, and file lookup by barcode value.
- [x] Verify tests fail because barcode service does not exist.
- [x] Add QR/barcode generation and lookup.
- [x] Add barcode panel to file details.
- [x] Run barcode tests and frontend build. Docker: `25 passed, 3 warnings` for `tests/test_barcode.py tests/test_file.py`; frontend: `npm.cmd run build`.

## Phase 8: Admin Console And Reporting

### Task 8.1: Admin Console Shell

**PRD Coverage:** Section 16.

**Files:**
- Create: `frontend/src/pages/AdminDashboard.tsx`
- Modify: `frontend/src/App.tsx`
- Modify: `frontend/src/components/Layout.tsx`
- Modify: `backend/app/api/v1/users.py`
- Test: `backend/tests/test_auth.py`

- [x] Write backend tests confirming admin-only APIs reject non-admin users.
- [x] Add Admin navigation visible only to admin users.
- [x] Create admin shell linking users/groups, storage, security, indexing, records, audit, reports, system health.
- [x] Run auth/security tests and frontend build. Docker: `16 passed, 3 warnings` for `tests/test_auth.py tests/test_security.py`; frontend: `npm.cmd run build`.

### Task 8.2: Storage Management And Quotas

**PRD Coverage:** 16.2.

**Files:**
- Create: `backend/app/models/quota.py`
- Create migration: `backend/alembic/versions/017_add_storage_quotas.py`
- Create: `backend/app/api/v1/storage.py`
- Create: `frontend/src/pages/AdminStorage.tsx`
- Test: `backend/tests/test_storage.py`

- [x] Write tests for quota configuration, usage calculation, upload rejection over quota, and storage summary.
- [x] Verify tests fail because quota logic does not exist.
- [x] Add quota API and upload enforcement.
- [x] Add storage admin UI.
- [x] Run storage tests and frontend build. Docker: `25 passed, 3 warnings` for `tests/test_storage.py tests/test_file.py`; frontend: `npm.cmd run build`.

### Task 8.3: Reports Module

**PRD Coverage:** Section 17.

**Files:**
- Create: `backend/app/api/v1/reports.py`
- Create: `frontend/src/pages/AdminReports.tsx`
- Test: `backend/tests/test_reports.py`

- [x] Write tests for usage, sharing, audit, retention, search, storage, and user activity report endpoints.
- [x] Verify tests fail because reports API does not exist.
- [x] Add report endpoints with CSV export where useful.
- [x] Add Reports page with filters and download actions.
- [x] Run report tests and frontend build. Docker: `8 passed, 3 warnings` for `tests/test_reports.py tests/test_audit.py tests/test_storage.py`; frontend: `npm.cmd run build`.

### Task 8.4: System Health Dashboard

**PRD Coverage:** 16.6, 18.

**Files:**
- Modify: `backend/app/main.py`
- Create: `backend/app/api/v1/system.py`
- Create: `frontend/src/pages/AdminSystemHealth.tsx`
- Test: `backend/tests/test_system.py`

- [x] Write tests for database, MinIO, Redis, Celery, OpenSearch, and migration health.
- [x] Verify tests fail for missing detailed system health API.
- [x] Add system health endpoint.
- [x] Add admin dashboard with service status and last job failures.
- [x] Run system tests and frontend build. Docker: `13 passed, 3 warnings` for `tests/test_system.py tests/test_auth.py`; frontend: `npm.cmd run build`.

## Phase 9: Integrations, Import, Export, And Webhooks

### Task 9.1: API Access And Tokens

**PRD Coverage:** FR-077.

**Files:**
- Create: `backend/app/models/api_token.py`
- Create migration: `backend/alembic/versions/018_add_api_tokens.py`
- Create: `backend/app/api/v1/api_tokens.py`
- Create: `frontend/src/pages/DeveloperSettings.tsx`
- Test: `backend/tests/test_api_tokens.py`

- [x] Write tests for token creation, hashed token storage, token authentication, revocation, and scoped access.
- [x] Verify tests fail because token auth does not exist.
- [x] Add API token model and auth dependency.
- [x] Add developer settings UI.
- [x] Run token tests and frontend build. Docker: `13 passed, 3 warnings` for `tests/test_api_tokens.py tests/test_auth.py`; frontend: `npm.cmd run build`.

### Task 9.2: Webhooks

**PRD Coverage:** FR-078.

**Files:**
- Create: `backend/app/models/webhook.py`
- Create migration: `backend/alembic/versions/019_add_webhooks.py`
- Create: `backend/app/api/v1/webhooks.py`
- Create: `backend/app/tasks/webhooks.py`
- Create: `frontend/src/pages/WebhookSettings.tsx`
- Test: `backend/tests/test_webhooks.py`

- [x] Write tests for webhook CRUD, event delivery queueing, signing, retry, and failure history.
- [x] Verify tests fail because webhooks do not exist.
- [x] Add webhook event publisher from file/folder/share/comment/version events.
- [x] Add webhook settings UI.
- [x] Run webhook tests and frontend build. Docker: `3 passed, 3 warnings` for `tests/test_webhooks.py tests/test_api_tokens.py`; frontend: `npm.cmd run build`.

### Task 9.3: Import And Export Tools

**PRD Coverage:** FR-079, FR-080.

**Files:**
- Create: `backend/app/api/v1/imports.py`
- Create: `backend/app/api/v1/exports.py`
- Create: `backend/app/tasks/imports.py`
- Create: `backend/app/tasks/exports.py`
- Create: `frontend/src/pages/AdminImportExport.tsx`
- Test: `backend/tests/test_import_export.py`

- [x] Write tests for bulk import job creation, import result reporting, export job creation, and export download.
- [x] Verify tests fail because import/export jobs do not exist.
- [x] Add import/export task APIs.
- [x] Add admin import/export UI.
- [x] Run import/export tests and frontend build. Docker: `3 passed, 3 warnings` for `tests/test_import_export.py tests/test_webhooks.py`; frontend: `npm.cmd run build`.

## Phase 10: Desktop Sync And Mobile

### Task 10.1: Sync API Foundation

**PRD Coverage:** FR-068, FR-069, FR-070, FR-071, FR-072, FR-073.

**Files:**
- Create: `backend/app/models/sync_device.py`
- Create: `backend/app/models/sync_event.py`
- Create migration: `backend/alembic/versions/021_add_sync.py`
- Create: `backend/app/api/v1/sync.py`
- Create: `frontend/src/pages/AdminDevices.tsx`
- Test: `backend/tests/test_sync.py`

- [x] Write tests for device registration, selective sync config, change listing, conflict detection, bandwidth preference storage, offline markers, and device revocation.
- [x] Verify tests fail because sync APIs do not exist.
- [x] Add sync models and API.
- [x] Add admin device management UI.
- [x] Run sync tests and frontend build. Docker: `3 passed, 3 warnings` for `tests/test_sync.py tests/test_import_export.py`; frontend: `npm.cmd run build`.

### Task 10.2: Responsive Web And Mobile Capture

**PRD Coverage:** FR-074, FR-075, FR-076.

**Files:**
- Modify: `frontend/src/components/Layout.tsx`
- Modify: `frontend/src/pages/Files.tsx`
- Modify: `frontend/src/components/UploadDropzone.tsx`
- Create: `frontend/src/components/MobileMetadataSheet.tsx`
- Test: frontend manual responsive checks

- [x] Add responsive breakpoints for sidebar, toolbar, file list, preview pane, and dialogs.
- [x] Add camera capture upload input on mobile.
- [x] Add mobile metadata sheet after capture/upload when required metadata exists.
- [x] Run frontend build. Completed with `npm.cmd run build`; this compose file has `nginx`, not a `frontend` service.
- [ ] Browser smoke check desktop, tablet, and phone widths. Blocked by local browser automation failure (`windows sandbox failed: spawn setup refresh`); Docker frontend returned HTTP 200 at `http://localhost:5173`.

## Phase 11: Backup, Restore, And Disaster Recovery

### Task 11.1: Backup And Restore Operations

**PRD Coverage:** Section 19.

**Files:**
- Create: `backend/app/api/v1/backups.py`
- Create: `backend/app/tasks/backups.py`
- Create: `frontend/src/pages/AdminBackups.tsx`
- Test: `backend/tests/test_backups.py`

- [x] Write tests for backup job creation, status reporting, restore dry-run, restore execution authorization, and backup listing.
- [x] Verify tests fail because backup APIs do not exist.
- [x] Add backup task wrappers for database and MinIO metadata manifests.
- [x] Add admin backup/restore UI.
- [x] Run backup tests and frontend build. Docker: `5 passed, 3 warnings` for `tests/test_backups.py tests/test_import_export.py`; frontend: `npm.cmd run build`.

## Phase 12: Final PRD Acceptance

### Task 12.1: End-To-End PRD Smoke Suite

**Files:**
- Create: `docs/prd-acceptance-checklist.md`
- Create or update: `backend/tests/test_integration.py`
- Create: `frontend/e2e/prd-smoke.spec.ts` if Playwright is introduced

- [x] Convert the coverage matrix into a user-facing acceptance checklist.
- [x] Add integration tests for register/login, create workspace/folder, upload, preview, search, share, metadata, tag, retention, legal hold, version restore, trash restore, admin report, and audit export.
- [x] Run: `docker compose up -d --build`
- [x] Run: `docker compose exec api pytest -q` (`145 passed, 1 skipped, 3 warnings`).
- [x] Run frontend build. Completed with `npm.cmd run build`; this compose file has `nginx`, not a `frontend` service.
- [ ] Run manual browser smoke through `http://localhost:5173`. Docker served HTTP 200; browser automation remains blocked by local node_repl/Playwright sandbox failure (`windows sandbox failed: spawn setup refresh`).
- [x] Update `docs/prd-coverage-matrix.md` so all FR-001 through FR-080 are `deployed` or explicitly documented as intentionally deferred.
