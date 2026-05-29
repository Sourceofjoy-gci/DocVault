# DocuVault Google Drive Hybrid Roadmap Design

## Purpose

DocuVault 3.0 should evolve from the current file repository skeleton into the Google Drive-style enterprise platform described in `DocuVault_Google_Drive_Style_PRD_v3.md`. The implementation should use a hybrid strategy: build the permission and access-control foundation first, then ship visible Drive-style user workflows in thin vertical slices.

This avoids building UI features that look complete but bypass access checks, and it keeps the roadmap deliverable in testable increments.

## Current State

The app already has a useful base:

- Authentication with JWT access and refresh tokens.
- User-owned workspaces with workspace types.
- Folder creation, navigation, breadcrumbs, rename, move, delete, restore, and folder trash.
- File upload, download, rename, move, delete, restore, duplicate hash detection, versions, and version restore.
- Basic metadata fields, tags, retention categories, and legal holds.
- Search API with OpenSearch attempt and PostgreSQL fallback.
- Docker Compose stack with PostgreSQL, MinIO, Redis, OpenSearch, Celery, nginx, Prometheus, and Grafana.
- React file browser with list/grid views, folder tree, toolbar, drag-and-drop upload, search page, trash page, inactive starred/shared pages, and preview pane component.

The main gaps against the v3 PRD are structural:

- Resource APIs do not enforce file/folder/workspace permissions beyond login and a small set of owner checks.
- There is no group, workspace membership, explicit permission, inherited permission, link share, or shared-with-me model.
- Search can expose any non-deleted file by name because it is not scoped to user access.
- Starred, shared-with-me, file activity, comments, notifications, upload requests, and admin dashboard routes are absent or not wired to real backend behavior.
- Upload processing tasks for malware scanning, thumbnails, OCR, and indexing are simulated and not surfaced as file lifecycle state.
- The frontend has Drive-style navigation labels, but not Home, Recent, Shared Drives, Upload Requests, Records, Admin Console, or real details/permissions/comments panels.

## Design Principles

1. **Permission checks before collaboration UI.** Every feature that exposes files or folders must use a shared access-checking service at the API layer.
2. **Ship vertical slices.** Each phase should produce user-visible behavior and automated tests, not only schema work.
3. **Keep Drive semantics explicit.** Personal space, team spaces, shared files, recent files, starred files, and trash should map to clear backend concepts.
4. **Make processing state visible.** Upload, scan, OCR, index, and preview work should update persisted status fields that the UI can render.
5. **Avoid premature enterprise breadth.** Desktop sync, external guest sharing, advanced retention disposition, and AI features stay out of the first implementation slice.

## Recommended Phasing

### Phase A: Permission Foundation

Goal: create the access-control primitives needed by every Drive-style workflow.

Add:

- Groups.
- Workspace memberships.
- Resource permissions for workspaces, folders, files, and later links.
- Permission levels from the PRD baseline: viewer, commenter, downloader, contributor, editor, manager, owner.
- Permission inheritance from workspace to folder to file.
- Central permission service used by all file, folder, workspace, search, metadata, tag, version, and governance endpoints.
- Audit events for permission changes and privileged access.

Scope decisions:

- Internal sharing only in this phase.
- No public links or external guests yet.
- Group records can be local database groups first; identity-provider mapping can come later.
- Permission enforcement must be backend-first. The frontend may hide unavailable actions, but hidden UI is not the security boundary.

Acceptance:

- A user can only list, read, download, search, modify, or delete resources they have permission for.
- Workspace owners/managers can add users or groups to a workspace.
- File/folder-specific permissions can grant access to a user outside the owner workspace.
- Search results include only resources accessible to the current user.
- Existing owner-only behavior continues to work.

### Phase B: Core Drive UX Completion

Goal: make the current app feel like the PRD's Drive-style surface using the permission foundation.

Add:

- Navigation: Home, My Drive, Shared Drives, Shared with Me, Recent, Starred, Trash, Records where authorized, Admin Console where authorized.
- Root folder handling for each workspace so users can enter a workspace directly.
- Real move dialog for files and folders.
- File click opens the preview/details pane.
- Details pane tabs: preview, metadata, permissions, activity, and versions. Comments get their own tab after the comments API exists.
- Star/unstar files and folders.
- Recent files based on opened, uploaded, and modified timestamps.
- Shared with Me view backed by explicit permissions.
- Bulk actions for delete, restore, download, move, tag assignment, and permission update where the backend supports them.

Scope decisions:

- Comments can start as a simple file comment list without mentions or notifications.
- PDF/image/text preview remains the first preview target; Office conversion can be a later subphase.
- Mobile-friendly layout improvements are included when touching the relevant components, but native apps remain out of scope.

Acceptance:

- Main navigation matches the PRD's Phase 1 Drive experience.
- Starred, Recent, Shared with Me, and Trash are backed by real API data.
- Preview/details panel opens from file browser and search results.
- Move works from context menu and bulk selection.
- UI controls reflect permission level.

### Phase C: Upload Processing and Lifecycle State

Goal: turn upload into a reliable ingestion pipeline with visible status.

Add:

- File lifecycle fields: uploaded, scanning, clean, quarantined, scan_failed, indexing, indexed, index_failed, ocr_pending, ocr_processing, ocr_complete, ocr_failed.
- Real Celery task chaining after upload.
- Malware scanning integration point with ClamAV.
- Indexing status persisted per file version.
- Thumbnail generation status for preview cards.
- Upload queue UI status beyond raw transfer progress.
- Retry controls for failed processing jobs.

Scope decisions:

- Resumable chunked upload is planned as a separate slice after the lifecycle state model exists.
- Quarantined files are hidden from normal downloads/previews until an admin releases or deletes them.

Acceptance:

- Upload returns quickly after storage commit.
- File row shows processing state.
- Failed scan/index jobs are visible and retryable.
- Quarantined files cannot be downloaded by ordinary users.

### Phase D: Search, OCR, Metadata, and Discovery

Goal: make files discoverable by content, metadata, tags, and OCR text.

Add:

- Extracted text storage for file versions.
- OCR task for images and scanned PDFs.
- OpenSearch indexing after permissions, metadata, tags, and extracted text are available.
- Facets for file type, owner/uploader, workspace, date, tags, metadata, retention, legal hold, shared status, and OCR status.
- Search snippets and highlighted match terms.
- Search within folder and workspace.
- Saved searches.
- Admin indexing/OCR dashboard.

Scope decisions:

- OCR language packs are configurable by environment variable first.
- Near-duplicate detection remains future scope.

Acceptance:

- Search respects permissions.
- Search can find files by filename, extracted text, tags, and metadata.
- OCR status appears in details panel and admin dashboard.
- Failed OCR/indexing jobs can be retried.

### Phase E: Governance, Admin, Backup, and Operations

Goal: round out the enterprise operating model after core collaboration is safe.

Add:

- Admin console with users, groups, storage, security, indexing/OCR, records, and system health sections.
- Storage analytics by user and workspace.
- Permission review reports.
- Audit export.
- Retention enforcement on deletion and purge.
- Legal hold UI.
- Disposition queue and approval records.
- Backup and restore procedures for PostgreSQL, MinIO, environment config, and search index rebuild.
- Docker environment profiles for development, UAT, small production, and medium production.

Scope decisions:

- Advanced disposition certificates and external sharing reports can follow once the basic admin console exists.
- Kubernetes profile remains future scope.

Acceptance:

- Admin users can inspect storage, permissions, audit, and processing failures.
- Deletion honors legal hold and retention state.
- Backup and restore docs are executable and tested.

## Data Model Direction

New core tables are added before UI work:

- `groups`: local groups for sharing and team access.
- `group_members`: user membership in groups.
- `workspace_members`: direct workspace membership and role.
- `resource_permissions`: explicit grants for workspace, folder, file, and future link resources.
- `file_access_events`: opened/downloaded/previewed events for Recent and audit.
- `stars`: user-specific starred files/folders.
- `comments`: file/folder comments with optional parent comment for threads later.
- `processing_jobs`: persistent scan/OCR/index/thumbnail job state.

Existing tables are extended conservatively:

- `workspaces`: quota fields, root folder reference if useful, type semantics for personal/team/records.
- `folders`: optional owner/manager field only if inheritance cannot satisfy ownership needs.
- `file_records`: lifecycle state, processing status summary, content object reference in a later storage-deduplication slice.
- `file_versions`: scan status, OCR status, extracted text reference, thumbnail key, index status.
- `audit_entries`: user agent and before/after metadata where safe.

## Backend Architecture

Add an `app/services/permissions.py` module as the central access boundary. API endpoints should call this service rather than duplicating permission logic.

The service should answer:

- Can the user view a resource?
- Can the user preview/download a file?
- Can the user upload into a folder?
- Can the user edit metadata/tags/comments?
- Can the user move/copy/delete/restore?
- Can the user share or manage permissions?
- Which resource IDs are visible to a user for search/listing?

Folder and file APIs should reject unauthorized access with `403` and missing resources with `404`. For resources the user cannot see, prefer `404` when revealing existence would leak information.

Search should depend on permission-scoped resource IDs or indexed ACL fields. PostgreSQL fallback must also enforce this scope.

## Frontend Architecture

Split the Drive experience into focused components:

- `DriveLayout`: sidebar, top search, storage/user footer.
- `DriveHome`: quick access and recent activity.
- `DriveBrowser`: folder/file listing, toolbar, selection state.
- `DetailsPanel`: preview, metadata, permissions, activity, comments, versions.
- `ShareDialog`: internal user/group sharing.
- `MoveDialog`: destination picker.
- `UploadQueue`: transfer and processing statuses.

The current `Files.tsx` is reduced over time. It currently owns data loading, selection, upload, context menu, rename dialog, and rendering composition. New feature work extracts reusable pieces instead of continuing to grow this file.

## Testing Strategy

Each phase should use test-first implementation:

- Backend API tests for permission decisions and endpoint behavior.
- Search tests that prove unauthorized files do not appear.
- Model/migration tests for each schema change that affects permissions or lifecycle state.
- Frontend build checks for TypeScript correctness.
- Browser smoke tests for the visible Drive workflows when browser automation is available.
- Docker compose smoke tests for health, readiness, upload, search, trash, and restore.

Permission tests are mandatory before shipping sharing, search, starred, recent, admin reports, or comments.

## Risks

- Permission logic can become scattered if not centralized. Mitigation: no endpoint-level custom ACL logic except through the permission service.
- UI can outpace backend security. Mitigation: hide unavailable actions only after backend checks exist.
- Search can leak file existence. Mitigation: implement search ACL filtering before richer search UX.
- Upload processing can become opaque. Mitigation: persist and display processing state from the first real ingestion pipeline slice.
- Scope can balloon because the PRD is broad. Mitigation: write separate implementation plans per phase and ship Phase A before starting Phase B.

## Non-Goals For The First Implementation Plan

- Public link sharing.
- External guest accounts.
- Desktop sync.
- Native mobile apps.
- AI classification.
- Near-duplicate detection.
- E-signature.
- Kubernetes deployment.
- Full Office document conversion.

## First Implementation Plan Boundary

The first implementation plan covers **Phase A: Permission Foundation** only.

It should deliver:

- Database migration and models for groups, group members, workspace members, and resource permissions.
- Permission service with tested access decisions.
- Endpoint enforcement for existing workspace, folder, file, search, metadata, tag, version, and governance routes.
- Minimal internal sharing API for assigning permissions to users and groups.
- Shared-with-me API backed by permissions.
- Audit events for grants/revocations.
- Focused frontend integration only where needed to prove sharing and shared-with-me work.

Phase B is planned separately after Phase A is merged and verified.
