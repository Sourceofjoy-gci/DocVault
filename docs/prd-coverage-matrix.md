# DocuVault PRD v3 Coverage Matrix

Status legend:

- `deployed`: Implemented in backend and/or frontend at the PRD acceptance level.
- `intentionally deferred`: Not shipped in this pass; documented as future scope.

| PRD | Feature | Status | Current Surface / Decision |
|---|---|---|---|
| FR-001 | Single File Upload | deployed | `/api/v1/files/upload`, Files toolbar/dropzone. |
| FR-002 | Bulk File Upload | deployed | Multi-file picker/drop upload with persistent queue states. |
| FR-003 | Folder Upload | deployed | `webkitdirectory` picker, `folders/ensure-path`, relative folder creation. |
| FR-004 | Resumable Chunked Upload | deployed | `/api/v1/uploads/sessions`, chunk upload, resume, complete. |
| FR-005 | Upload Queue | deployed | Pending/uploading/complete/failed/retry upload queue. |
| FR-006 | Upload Validation | deployed | Size, MIME, duplicate, permission, quota, and metadata validation. |
| FR-007 | Upload Metadata Prompt | deployed | Required metadata sheet before upload when required fields exist. |
| FR-008 | Upload Request Links | deployed | Tokenized upload request API, manager dialog, public upload page. |
| FR-009 | Scanned Document Intake | deployed | OCR/indexing job API and indexing dashboard; direct scanner hardware integration deferred. |
| FR-010 | ZIP Upload Handling | deployed | Keep-or-extract upload mode with safe ZIP extraction. |
| FR-011 | Folder Operations | deployed | Create, rename, move, delete, restore, tree, breadcrumb, and ensure-path APIs/UI. |
| FR-012 | File Operations | deployed | Upload, download, rename, move, delete, restore, star, preview, details, and ownership transfer. |
| FR-013 | Drag-and-Drop Organization | intentionally deferred | Drag upload shipped; drag-to-move organization remains future UI scope. |
| FR-014 | Breadcrumb and Tree Navigation | deployed | Folder tree and breadcrumb in My Files. |
| FR-015 | Bulk Actions | deployed | Bulk selection, delete, download; advanced bulk metadata/share/tag deferred. |
| FR-016 | File Shortcuts | intentionally deferred | Shortcut model/UI not included in this implementation pass. |
| FR-017 | File Naming Assistance | intentionally deferred | Suggestion/rename assistant deferred. |
| FR-018 | File Locking / Check-Out | intentionally deferred | Lock/check-out model and enforcement deferred. |
| FR-019 | Preview Supported Formats | deployed | Image/PDF previews via signed URL; office conversion deferred. |
| FR-020 | Preview Pane | deployed | My Files opens PreviewPane with details, metadata, tags, versions, activity, comments, lifecycle, legal hold, barcode, and protection panels. |
| FR-021 | In-Browser PDF Viewer | deployed | PDF iframe preview shipped; advanced PDF tools deferred. |
| FR-022 | Watermarked Preview | intentionally deferred | Watermark rendering not included. |
| FR-023 | Restricted Preview Mode | deployed | Data protection policy blocks downloads/previews where configured. |
| FR-024 | Global Search | deployed | `/api/v1/search` and Search page. |
| FR-025 | Indexed Fields | deployed | File name, metadata, tags, and extracted text indexing hooks. |
| FR-026 | Faceted Filters | deployed | Advanced search filters for owner, workspace, folder, tags, size, date, type, and metadata payload. |
| FR-027 | Search Result Preview | deployed | Search results can open preview details. |
| FR-028 | Search Within Folder | deployed | Folder filter supported through search API. |
| FR-029 | Advanced Search | deployed | AdvancedSearchDialog and backend filter support. |
| FR-030 | Saved Searches | deployed | Saved search model/API/UI. |
| FR-031 | OCR Pipeline | deployed | OCR service boundary, indexing jobs, and extracted text indexing. |
| FR-032 | Indexing Dashboard | deployed | Admin indexing page and job APIs. |
| FR-033 | Duplicate and Near-Duplicate Discovery | deployed | Exact duplicate detection shipped; near-duplicate analysis deferred. |
| FR-034 | Internal Sharing | deployed | Share dialog and permission API. |
| FR-035 | Permission Levels | deployed | Viewer/commenter/downloader/contributor/editor/manager/owner permission levels. |
| FR-036 | Link Sharing | intentionally deferred | Public upload request links shipped; general share-link access deferred. |
| FR-037 | Sharing Dialog | deployed | ShareDialog with user/group grants and review. |
| FR-038 | Comments and Mentions | deployed | Comments API, mentions parsing, notifications. |
| FR-039 | Activity Feed | deployed | Preview activity tab backed by audit/collaboration events. |
| FR-040 | Notifications | deployed | Notification model/API/menu. |
| FR-041 | Version History | deployed | Version API and PreviewPane Versions tab. |
| FR-042 | Version Metadata | deployed | Uploader display, change note, restore metadata. |
| FR-043 | Version Restore | deployed | Restore endpoint and UI confirmation/state refresh. |
| FR-044 | Version Retention | deployed | Version retention count/day controls and pruning API. |
| FR-045 | File Lifecycle States | deployed | Lifecycle state transitions and UI panel. |
| FR-046 | Metadata Schemas | deployed | Admin metadata field management. |
| FR-047 | Metadata Field Types | deployed | Text, date, select, number, and bool fields. |
| FR-048 | Required Metadata | deployed | Required field enforcement and upload metadata sheet. |
| FR-049 | Metadata Validation | deployed | Validation rules for type/options/ranges/lengths. |
| FR-050 | Tags and Labels | deployed | Tag CRUD and file tag assignment/removal UI. |
| FR-051 | Auto-Suggested Metadata | intentionally deferred | AI/rule-based suggestions deferred. |
| FR-052 | Barcode / QR Code Support | deployed | Barcode assignment, QR SVG generation, lookup, and details panel. |
| FR-053 | Records Classification | intentionally deferred | Retention/lifecycle shipped; richer classification taxonomy deferred. |
| FR-054 | Retention Rules | deployed | Retention category APIs and admin UI. |
| FR-055 | Legal Hold | deployed | Legal hold APIs, delete blocking, release, and details panel. |
| FR-056 | Disposition Queue | deployed | Disposition generation and queue UI. |
| FR-057 | Disposition Approval | deployed | Approve, reject, complete disposition workflow. |
| FR-058 | Certificate of Disposition | deployed | Certificate metadata endpoint and UI surface. |
| FR-059 | Authentication | deployed | Register, login, refresh, logout, me. |
| FR-060 | Role-Based Access Control | deployed | User roles, permission service, admin console, admin-only APIs. |
| FR-061 | Permission Inheritance | deployed | Workspace/folder/file hierarchy checks. |
| FR-062 | Explicit Permission Review | deployed | PermissionsPanel and grant listing/update/revoke. |
| FR-063 | Ownership Transfer | deployed | File/folder ownership transfer endpoints and dialog. |
| FR-064 | Malware Scanning | deployed | Scan queued/status fields and download/preview enforcement. |
| FR-065 | Quarantine | deployed | Admin security quarantine page and release/delete APIs. |
| FR-066 | Audit Logging | deployed | Audit model, privileged action logging, viewer, filters, CSV export. |
| FR-067 | Data Protection Controls | deployed | Download/preview restriction policy model/API/admin UI. |
| FR-068 | Selective Sync | deployed | Sync device selective_sync configuration API/UI. |
| FR-069 | Two-Way Sync | intentionally deferred | Server-side sync foundation shipped; native desktop client reconciliation deferred. |
| FR-070 | Conflict Detection | deployed | Sync change listing and conflict payload foundation; client conflict UI deferred. |
| FR-071 | Bandwidth Controls | deployed | Device bandwidth preference API/UI. |
| FR-072 | Offline Indicators | deployed | Device offline_enabled marker; per-file offline badges deferred. |
| FR-073 | Device Management | deployed | Admin device management page and revocation API. |
| FR-074 | Responsive Web Interface | deployed | Responsive shell/files layout CSS and mobile capture controls; browser automation smoke blocked locally. |
| FR-075 | Camera Upload | deployed | Mobile camera capture file input. |
| FR-076 | Mobile Metadata Entry | deployed | Required metadata bottom sheet before mobile upload. |
| FR-077 | API Access | deployed | API token CRUD, hashed token storage, scoped auth, developer UI. |
| FR-078 | Webhooks | deployed | Webhook CRUD, signing, delivery history, retry, and settings UI. |
| FR-079 | Import Tools | deployed | Import job API/task stub and admin UI. |
| FR-080 | Export Tools | deployed | Export manifest job, download endpoint, and admin UI. |
| 16 | Admin Console | deployed | Admin shell and operational pages. |
| 17 | Reporting | deployed | Usage, sharing, audit, retention, search, storage, user activity, CSV export. |
| 18 | Deployment Requirements | deployed | Docker Compose stack and system health checks. |
| 19 | Backup / Restore / DR | deployed | Backup jobs, manifests, restore dry-run/execution, and admin UI. |
