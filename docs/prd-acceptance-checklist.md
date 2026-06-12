# DocuVault PRD v3 Acceptance Checklist

## Verification Summary

- [x] Backend backup/restore focused suite passed: `docker compose run --rm --build api pytest tests/test_backups.py tests/test_import_export.py -q`.
- [x] PRD lifecycle integration suite passed: `docker compose run --rm --build api pytest tests/test_integration.py -q`.
- [x] Frontend production build passed: `npm.cmd run build` from `frontend/`.
- [x] Docker frontend was served successfully at `http://localhost:5173` with HTTP 200.
- [ ] Manual desktop/tablet/phone browser smoke remains blocked by local browser automation failure: `windows sandbox failed: spawn setup refresh`.

## Core User Flows

- [x] Register, login, refresh/me, and protected route access.
- [x] Create workspace and folder.
- [x] Upload single files, multiple files, folders, ZIP archives, and large chunked files.
- [x] Upload queue states, validation, quota enforcement, duplicate detection, and retry.
- [x] Preview supported image and PDF files.
- [x] Search by name/content-backed index fallback, advanced filters, and saved searches.
- [x] Share files/folders with users and groups through permission levels.
- [x] Edit metadata values and tags from file details.
- [x] View activity, comments, mentions, and notifications.
- [x] Version listing, version metadata, and restore flow.
- [x] Trash listing, restore, and permanent delete.

## Governance, Security, And Admin

- [x] Retention categories, lifecycle state, legal hold, disposition approval, and disposition certificate metadata.
- [x] Malware scan status, quarantine listing, admin release/delete, and download/preview enforcement.
- [x] Data protection policy enforcement for downloads and previews.
- [x] Ownership transfer for files and folders.
- [x] Audit viewer, filters, and CSV export.
- [x] Admin console pages for users, groups, storage, indexing, security, audit, data protection, disposition, reports, system health, import/export, devices, and backups.
- [x] Storage quota management and storage usage summaries.
- [x] System health endpoint and dashboard for database, MinIO, Redis, Celery, OpenSearch, and migrations.

## Integrations And Operations

- [x] API token creation, hashed storage, scoped token authentication, and revocation.
- [x] Webhook endpoint CRUD, signing, queued delivery records, retry, and settings UI.
- [x] Import job creation/status and export manifest generation/download.
- [x] Sync device registration, selective sync preferences, change listing, bandwidth preference, offline flag, and device revocation.
- [x] Backup job creation/listing/status, database/MinIO manifests, restore dry-run, restore execution authorization, and backup admin UI.

## Intentional Deferrals

- [ ] Native desktop two-way sync client and background filesystem reconciliation.
- [ ] Office document conversion, rich PDF controls, annotations, and watermarked previews.
- [ ] Link-sharing workflow separate from upload request links.
- [ ] Drive shortcuts, naming suggestions, file locking/check-out, and drag-to-reorganize.
- [ ] AI-assisted metadata suggestions and advanced records classification taxonomy.
