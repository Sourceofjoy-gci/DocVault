# DocuVault User and Technical Manual

Generated: 2026-08-12

## 1. Purpose of This Manual

This manual explains how to use, administer, support, and integrate with DocuVault. It is written for two audiences:

- End users who need to upload, organize, find, share, preview, comment on, recover, and manage documents.
- Technical users who need to understand how the system is built, how data is related, which APIs exist, and how operational services work together.

DocuVault is a self-hosted enterprise document repository. It provides a Google Drive-style document experience with enterprise controls for permissions, metadata, retention, audit, data protection, security, reporting, backups, and integrations.

## 2. Application Overview

DocuVault has four main layers:

- Web application: React and Vite frontend used in the browser.
- API service: FastAPI backend exposed under `/api/v1`.
- Data services: PostgreSQL for metadata, MinIO for file binaries, Redis for background coordination, and OpenSearch for indexing and search.
- Operations services: Celery worker, Nginx, Prometheus, Grafana, Traefik, and optional Keycloak.

Most users interact through the web application. Integrators and administrators can also interact through the REST API and the generated FastAPI API documentation.

## 3. User Types and Responsibilities

| User type | Main responsibilities | Typical screens |
| --- | --- | --- |
| End user | Upload, browse, preview, download, search, share, tag, comment, star, and recover files | My Files, Shared with Me, Starred, Trash, Search |
| Administrator | Manage users indirectly through roles, groups, metadata, storage, retention, security, audit, reports, backups, sync devices, and system health | Admin Console and Admin pages |
| Developer or integrator | Create API tokens, configure webhooks, call REST APIs, automate imports and exports | Developer, Webhooks, API docs |
| External uploader | Upload a file through a public upload request link without logging in | Upload Request page |

## 4. Accessing the Application

### 4.1 Local Development URLs

When running the Docker Compose stack locally, the main service URLs are:

| Service | URL |
| --- | --- |
| Frontend | `http://localhost:5173` |
| API | `http://localhost:8001` |
| API documentation | `http://localhost:8001/docs` |
| MinIO Console | `http://localhost:9011` |
| Prometheus | `http://localhost:9091` |
| Grafana | `http://localhost:3001` |
| Keycloak, optional | `http://localhost:8080` |

### 4.2 Local Development Credentials

These credentials are for local development only:

| Account | Credentials |
| --- | --- |
| DocuVault admin | No default credential; use the audited one-time bootstrap procedure and force password replacement on first login. |
| MinIO console | `docuvault` / `docuvaultsecret` |
| Grafana | `admin` / `admin` |
| Keycloak, optional | `admin` / `admin123` |

Change secrets before any non-local deployment.

### 4.3 Login

1. Open the frontend URL.
2. Go to `/login`.
3. Enter your email address and password.
4. Select Login.

After login, the application opens the protected DocuVault shell and routes you to My Files.

### 4.4 Registration

1. Go to `/register`.
2. Enter email, password, and display name.
3. Submit the form.

The backend creates the user account and returns the user profile. API clients should call the login endpoint after registration to receive an access token; the response also sets the refresh token as a browser cookie. If the browser registration flow does not place you directly into My Files, go to `/login` and sign in with the newly created account.

### 4.5 Logout

Use the Logout button at the bottom of the left sidebar. The backend revokes the refresh session and expires its cookie, while the frontend clears the in-memory access token and returns to the login screen.

## 5. Main Navigation

After signing in, the left sidebar contains the main application areas:

| Navigation item | Purpose |
| --- | --- |
| My Files | Main file and folder workspace |
| Shared with Me | Files shared directly or through group permissions |
| Starred | Files marked for quick access |
| Trash | Soft-deleted files and folders that can be restored; permanent deletion is restricted to System Administrators |
| Developer | API token management |
| Webhooks | Outbound webhook configuration and delivery history |

Users with `admin` role also see the Admin section:

| Admin item | Purpose |
| --- | --- |
| Console | User summary dashboard |
| Groups | Group and group membership management |
| Metadata | Structured metadata field definitions |
| Governance | Retention categories and legal holds |
| Storage | Storage usage and quotas |
| Indexing | OCR and indexing job monitoring |
| Security | Quarantine management for unsafe file versions |
| Audit | Audit search and CSV export |
| Data Protection | File-level preview and download restrictions |
| Disposition | Retention-driven disposal workflow |
| Import / Export | Import and export jobs |
| Devices | Sync device registration and change stream |
| Reports | Usage, sharing, audit, retention, search, storage, and activity reports |
| System Health | Backend health checks |
| Backups | Backup and restore jobs |

The top bar includes global search and notifications.

## 6. Core Concepts

### 6.1 Workspace

A workspace is the highest-level content boundary. Workspaces can represent personal, team, department, records, or archived areas. A workspace owns folders, retention categories, metadata fields, and workspace memberships.

### 6.2 Folder

A folder belongs to one workspace. Folders can be nested by using a parent folder relationship. A folder may contain child folders and files.

### 6.3 File Record

A file record stores the business identity and metadata for a file. It contains the name, MIME type, size, hash, folder, uploader, lifecycle state, current version, barcode fields, deletion state, and retention settings.

The actual file bytes are not stored directly in PostgreSQL. They are stored in MinIO. PostgreSQL stores the file record and version metadata.

### 6.4 File Version

A file can have multiple versions. Each version points to a MinIO storage key, hash, size, creator, creation timestamp, optional change note, and scan status. The file record points to the current version.

### 6.5 Metadata Field and Metadata Value

Metadata fields define structured business data such as department, client, invoice number, document type, review status, or retention class. Metadata values attach field values to individual files.

### 6.6 Tag

Tags are lightweight labels attached to files. They are useful for flexible classification where a formal metadata field is not required.

### 6.7 Permission

Resource permissions grant users or groups access to workspaces, folders, or files. Permissions are ranked from least to most powerful:

1. `viewer`
2. `commenter`
3. `downloader`
4. `contributor`
5. `editor`
6. `manager`
7. `owner`

Ordinary effective permission is the strongest applicable ownership, workspace membership, group, explicit-grant, or inherited permission. Administrators are not converted into ordinary resource owners. Approved business roles instead use named document actions, so automatic document management does not accidentally grant ownership transfer, new-file upload, or estate-workflow authority.

System Administrator, Master, and Deputy Master can manage existing uploaded documents globally. Assistant Masters receive the approved actions within assigned Region / Office estate roots and descendants. Explicit shares continue to work outside station scope.

### 6.8 Soft Delete and Trash

Deleting a file or folder moves it to Trash by setting deletion fields. Authorized users can restore returned Trash items. Only a System Administrator can permanently delete them; resource ownership and explicit owner grants do not bypass this boundary. Permanent deletion removes the record path from normal recovery workflows, remains blocked by active legal holds, and is recorded in the audit trail.

### 6.9 Governance

Governance controls how long records are retained and whether they can be disposed of. Retention categories define retention periods and disposal actions. Legal holds prevent disposal while the hold is active.

### 6.10 Data Protection

Data protection policies apply targeted restrictions to a file. A policy can disable downloads, disable previews, and record the reason.

### 6.11 Audit

Audit records capture important actions with user, resource, action, timestamp, IP address, user agent, and metadata context.

## 7. End-User Workflows

### 7.1 Browse Files and Folders

1. Select My Files in the sidebar.
2. Use the folder tree on the left side of the file area to choose a workspace or folder.
3. Open a folder by selecting it in the list or grid.
4. Use breadcrumbs to move back up the folder hierarchy.
5. Switch between List and Grid view from the toolbar.
6. Sort by name, size, or modified date.

At the workspace root, DocuVault lists root folders. Inside a folder, it lists both child folders and files.

### 7.2 Create a Folder

1. Open My Files.
2. Navigate to the location where the folder should be created.
3. Select New folder.
4. Enter the folder name.
5. Confirm.

If you create a folder inside another folder, the new folder uses that folder as its parent. If you create at the root, it is created under the active workspace.

### 7.3 Upload Files

DocuVault supports several upload methods:

- Upload button for normal file selection.
- Drag and drop into the file area.
- Capture on mobile devices for camera input.
- Folder upload for uploading a local folder tree.
- Public upload request links for external users.

Standard upload flow:

1. Open My Files.
2. Navigate to the destination folder.
3. Select Upload or drag files into the file area.
4. If the file is a ZIP archive, choose whether to keep it as a ZIP or extract it.
5. If required metadata fields exist, complete the required metadata form.
6. Watch the progress indicator until the upload completes.

If no folder is selected, the frontend creates or uses an `Uploads` folder in the active workspace.

Large files above 10 MB use chunked upload sessions. The frontend splits them into 5 MB chunks, uploads each chunk, and completes the session when all chunks are present.

### 7.4 Upload a Folder

1. Open My Files.
2. Select Folder upload.
3. Choose a local folder.
4. DocuVault preserves the folder path by creating any missing folders under the upload destination.
5. Files are uploaded into the matching generated folder structure.

If a ZIP appears inside the uploaded folder, DocuVault can keep or extract it based on the user prompt.

### 7.5 Preview a File

1. Open My Files.
2. Select a file.
3. The preview pane opens on the right.
4. Image and PDF files display inline when preview is available.
5. Other file types show file details and indicate that preview is unavailable.

Preview may be blocked by a data protection policy. If previews are disabled for the file, the backend can deny preview access even if the user can see the file.

### 7.6 Download a File

1. Right-click a file or select it and use the toolbar.
2. Choose Download.
3. The browser downloads the file.

Download may be blocked by data protection policy. Users may also need enough permission to download the file.

### 7.7 Rename a File or Folder

1. Right-click the file or folder.
2. Choose Rename.
3. Enter the new name.
4. Confirm.

Renaming changes the metadata record. It does not rewrite the binary content in MinIO.

### 7.8 Move a File or Folder

1. Right-click the file or folder.
2. Choose Move.
3. Select the destination folder.
4. Confirm.

Files must be moved into a folder. Folders can be moved under another folder or to a root-level destination depending on the move dialog selection.

### 7.9 Delete, Restore, and Permanently Delete

Delete:

1. Right-click a file or folder.
2. Choose Delete.
3. The item is moved to Trash.

Restore:

1. Open Trash.
2. Find the deleted file or folder.
3. Select Restore.

Permanent delete (System Administrator only):

1. Open Trash.
2. Find the deleted item.
3. Select Permanent delete.

Master, Deputy Master, Assistant Master, and ordinary owners do not see the **Empty Trash** control and receive a denial if they call a permanent-delete endpoint directly. Permanent deletion should be treated as an irreversible administrative action unless database or object storage backups are restored.

### 7.10 Bulk Actions

In list view, select checkboxes next to files or folders. The toolbar shows the number selected and exposes bulk actions:

- Download selected files.
- Move selected items, where supported by the frontend control.
- Delete selected items.
- Clear selection.

Bulk download applies to files. Folders are skipped for direct download unless a separate export job is used.

### 7.11 Star and Unstar Files

1. In My Files, select the star button next to a file.
2. Starred files appear on the Starred page.
3. Select the star again or use Starred page controls to remove the star.

Stars are user-specific. Starring a file does not affect other users.

### 7.12 View Shared Files

1. Select Shared with Me.
2. Review files shared with your account or groups.
3. Open files as permitted.

The page shows the effective shared file list returned by the backend.

### 7.13 Search

Global search:

1. Use the search box in the top bar.
2. Enter a query.
3. Submit to open the Search page.

Advanced search supports filters such as:

- Query text.
- File type.
- Owner.
- Workspace.
- Folder.
- Tags.
- Minimum and maximum size.
- Date range.
- Sort order.
- Pagination.

Saved searches allow users to preserve common query and filter combinations.

### 7.14 Add Tags to a File

1. Open a file preview.
2. In the Details tab, use the Tag editor.
3. Add a tag name.
4. Remove tags when they no longer apply.

Tags are shared classification labels. A tag can be attached to many files.

### 7.15 Edit File Metadata

1. Open a file preview.
2. In the Details tab, locate the Metadata panel.
3. Fill in values for available fields.
4. Save each value.

Required metadata fields can also appear during upload. This ensures files enter the repository with required business information.

### 7.16 Comments

1. Open a file preview.
2. Select the Comments tab.
3. Add a comment.
4. View existing comments.

Comments are attached to the file record, not to a specific file version.

### 7.17 Activity

1. Open a file preview.
2. Select the Activity tab.
3. Review recent file-related events and comments.

Activity helps users understand what happened to a file without searching the full audit log.

### 7.18 Versions

1. Open a file preview.
2. Select the Versions tab.
3. Review version number, size, date, creator, change note, and current status.
4. Restore an older version when needed.

Restoring a previous version makes it the current version. The original version history remains available unless pruned.

### 7.19 Lifecycle Settings

1. Open a file preview.
2. In Details, use the Lifecycle panel.
3. Update lifecycle state.
4. Set retention category or version retention rules.
5. Prune versions when appropriate.

Lifecycle controls affect retention behavior and version cleanup.

### 7.20 Legal Holds

1. Open a file preview.
2. In Details, use the Legal Hold panel.
3. Place a hold with a reason.
4. Release the hold when it no longer applies.

Legal holds prevent normal disposal workflows for the file.

### 7.21 Data Protection Policy

1. Open a file preview.
2. In Details, use the Data Protection panel.
3. Disable downloads, previews, or both.
4. Provide a reason.
5. Save the policy.

This controls file actions without changing the file location or broad permissions.

### 7.22 Barcode Assignment and Lookup

1. Open a file preview.
2. Use the Barcode panel.
3. Assign a barcode value and format.
4. Use barcode lookup APIs to resolve a barcode value to a file.

Barcode values are unique on file records.

### 7.23 Transfer Ownership

1. Open a file preview or right-click a folder where ownership transfer is supported.
2. Select Transfer owner.
3. Search for the new owner.
4. Confirm the transfer.

Ownership transfer changes responsibility for the file or folder. It is separate from sharing.

### 7.24 Public Upload Request Links

Internal user flow:

1. Open My Files.
2. Right-click a folder.
3. Choose Request upload.
4. Enter an optional title.
5. Optionally set an expiry date and maximum uses.
6. Create the link.
7. Share the generated public URL with the external uploader.

External uploader flow:

1. Open the upload request URL.
2. Select Choose file.
3. Upload the file.
4. Wait for completion.

External uploaders do not need to sign in. The backend validates the request token, activity status, expiry, and max-use count.

## 8. Administrator Workflows

### 8.1 Admin Console

The Admin Console summarizes users:

- Total users.
- Active users.
- Inactive users.
- Admins.
- Editors.
- Viewers.

Use this screen as a quick health indicator for account population.

### 8.2 Users, Roles, and Station Assignments

Open **Admin > Users** to select an account, edit supported profile fields, manage effective business roles, reset passwords, and administer Region / Office assignments when authorized.

To replace station assignments:

1. Select an active user other than your own account.
2. Under **Station Assignments**, select the complete required set. Multiple stations are supported.
3. Select **Save Station Assignments**.
4. Confirm the success message and the refreshed selections.

The authoritative catalog is Mbabane, Manzini, Nhlangano, Siteki, Lobamba, Siphofaneni, Simunye, Hlathikhulu, and Pigg's Peak. Assignments are stored even if Assistant Master is not currently assigned, but they become effective for automatic station document access only while Assistant Master is an effective role. Removing an assignment revokes that automatic access on the next request.

Blank or unrecognized `file_identification.region_office` metadata grants no automatic Assistant Master access. The estate creator and users with ordinary individual or group access retain access so the metadata can be corrected. Explicitly shared files outside a user's stations remain available through **Shared with Me**.

### 8.3 Groups

Groups simplify permission management.

Create a group:

1. Open Admin > Groups.
2. Enter a group name.
3. Create the group.

Add a member:

1. Select a group.
2. Search for a user.
3. Add the user.

Remove a member:

1. Select a group.
2. Find the member.
3. Remove the member.

Delete a group:

1. Select the group.
2. Delete it.

Group permissions can be granted to files, folders, or workspaces through the Share dialog and permissions APIs.

### 8.4 Metadata Administration

Metadata fields define structured values that can be assigned to files.

Create a metadata field:

1. Open Admin > Metadata.
2. Select a workspace scope or leave the field global where supported.
3. Enter a field name.
4. Choose a field type: `text`, `date`, `select`, `number`, or `bool`.
5. Mark the field required if uploads should collect it.
6. Add validation rules if needed.
7. Save.

Required metadata fields appear during upload for files entering that workspace.

### 8.5 Governance

Retention categories:

1. Open Admin > Governance.
2. Select workspace scope when needed.
3. Create a retention category with name, retention days, and disposal action.
4. Update disposal action or retention days as policy changes.
5. Delete obsolete categories only when safe.

Legal holds:

- Legal holds are placed on files from file panels or governance APIs.
- Holds store file, reason, placing user, placed time, and release time.
- A released hold no longer blocks disposition.

### 8.6 Disposition

Disposition is the review and completion process for retention-based disposal.

1. Open Admin > Disposition.
2. Generate disposition candidates.
3. Review the queue.
4. Approve or reject each candidate.
5. Complete an approved item with action and reason.
6. Retrieve a disposition certificate for evidence.

Disposition records reference the file and retention category. They preserve who requested, approved, rejected, or completed the action.

### 8.7 Data Protection

Administrators can manage file-level data protection from Admin > Data Protection or from a file preview.

Policy options:

- Disable downloads.
- Disable previews.
- Store a reason.

Use data protection when a file should remain visible but certain actions must be blocked.

### 8.8 Security and Quarantine

Admin > Security manages quarantined file versions.

Available actions:

- View quarantined versions.
- Quarantine a version through the API.
- Release a quarantined version.
- Delete a quarantined version.

Quarantine is version-based. A file can have a version marked unsafe without changing the full file record.

### 8.9 Audit

Admin > Audit allows administrators to search audit entries by:

- User.
- Action.
- Resource type.
- Resource ID.
- Date range.
- Offset and limit.

Audit results can be exported as CSV.

Use audit for compliance review, incident investigation, and operational reporting.

### 8.10 Storage

Admin > Storage shows storage usage and quotas.

Storage summary includes:

- Total storage bytes.
- File count.
- Workspace scope.
- Related quotas.

Quota scopes:

- Global.
- Workspace.
- User.

Quotas are stored in bytes. The frontend converts entered values into bytes where applicable.

### 8.11 Indexing

Admin > Indexing lists indexing jobs. OCR jobs can be created for files through the API.

Indexing jobs track:

- File ID.
- File version ID.
- Job type.
- Status: queued, running, completed, failed.
- Extracted text.
- Error message.
- Created, updated, and completed timestamps.

OpenSearch is included in the stack for indexing and retrieval.

### 8.12 Reports

Admin > Reports exposes operational report endpoints:

- Usage.
- Sharing.
- Audit.
- Retention.
- Search.
- Storage.
- User activity.

Reports can be exported as CSV.

### 8.13 Import and Export

Import jobs:

1. Open Admin > Import / Export.
2. Select a workspace.
3. Enter a source URI.
4. Create the import job.
5. Monitor job status.

Export jobs:

1. Open Admin > Import / Export.
2. Select a workspace.
3. Create an export job.
4. Monitor job status.
5. Download the export artifact when complete.

Import and export jobs store parameters, result data, artifact data, status, and completion time.

### 8.14 Sync Devices

Admin > Devices displays sync devices and recent changes.

Device registration includes:

- Device name.
- Platform.
- Selective sync configuration.
- Bandwidth preference.
- Offline enabled flag.

Devices can be updated or revoked. Sync clients can request changes since a revision.

### 8.15 Backups and Restores

Admin > Backups manages backup jobs and restore jobs.

Create backup:

1. Enter an optional label.
2. Choose whether to include MinIO content.
3. Create the backup job.
4. Monitor completion.

Restore:

1. Select a backup job.
2. Choose dry-run or real restore.
3. Enter a target.
4. Create the restore job.

Backup jobs store operation type, status, parameters, manifest, result, requester, and completion time.

### 8.16 System Health

Admin > System Health calls the system health API and displays checks.

Backend health endpoints:

- `/health`: liveness check.
- `/ready`: database and MinIO readiness check.
- `/metrics`: Prometheus metrics.
- `/api/v1/system/health`: application-level health response used by the frontend.

## 9. Developer and Integration Workflows

### 9.1 API Tokens

API tokens allow external systems to call DocuVault without an interactive browser session.

Create a token:

1. Open Developer.
2. Enter a token name.
3. Enter scopes.
4. Optionally set expiration.
5. Create the token.
6. Copy the raw token immediately.

The backend stores only a SHA-256 hash and token prefix. The raw token is only returned at creation time.

Revoke a token:

1. Open Developer.
2. Find the token.
3. Select Revoke.

Revocation sets `revoked_at`; it does not need to delete the row.

### 9.2 API Authentication

The backend accepts two token styles:

- JWT access tokens issued by login and refresh endpoints.
- API tokens that start with `dv_`.

The frontend keeps the short-lived access token in memory and attaches it as a bearer token. The refresh token is held in an `HttpOnly`, `SameSite=Strict` cookie scoped to `/api/v1/auth`; it is also marked `Secure` in staging and production. Page reloads restore a session through the refresh endpoint, which rotates the refresh token and returns a new access token. A 401 from a protected API call clears the in-memory access token and returns the browser to `/login`; expected 401 responses from login, refresh, and password-change requests remain on their current authentication screen so that the UI can show the error.

API clients should send:

```http
Authorization: Bearer <token>
```

### 9.3 Webhooks

Webhooks send DocuVault events to external systems.

Create a webhook:

1. Open Webhooks.
2. Enter the target URL.
3. Enter event names.
4. Optionally enter a secret.
5. Create the webhook.

Manage delivery:

- Toggle active status.
- Send a test event.
- View delivery history.
- Retry a failed delivery.
- Delete the endpoint.

Webhook deliveries store event type, payload, signature, status, attempt count, error, and timestamps.

### 9.4 API Documentation

When the backend is running, open:

```text
http://localhost:8001/docs
```

This generated OpenAPI page provides exact request and response models for the current backend.

## 10. Technical Architecture

### 10.1 Frontend

The frontend is a React 18 application built with Vite. It uses:

- React Router for page routing.
- TanStack Query for server state and cache invalidation.
- Axios for HTTP calls.
- React Hot Toast for user notifications.

Important frontend files:

| File | Purpose |
| --- | --- |
| `frontend/src/App.tsx` | Defines routes and protected route wrapper |
| `frontend/src/components/Layout.tsx` | Main sidebar, top bar, global search, notifications |
| `frontend/src/api/client.ts` | Central Axios client and typed API wrappers |
| `frontend/src/hooks/useFiles.ts` | File, folder, upload, star, and mutation hooks |
| `frontend/src/types/index.ts` | TypeScript interfaces for API data |

### 10.2 Backend

The backend is a FastAPI application. It uses:

- SQLAlchemy async ORM.
- Alembic migrations.
- PostgreSQL through `asyncpg`.
- MinIO through `boto3`.
- Redis and Celery for background work.
- Prometheus client metrics.
- OpenSearch client for search/indexing support.

Important backend paths:

| Path | Purpose |
| --- | --- |
| `backend/app/main.py` | FastAPI app, API router mount, health and metrics |
| `backend/app/api/v1` | Versioned API route modules |
| `backend/app/models` | SQLAlchemy data model |
| `backend/app/services` | Permission, storage quota, OCR, metadata, barcode, search, ZIP import logic |
| `backend/app/tasks` | Celery task modules |
| `backend/alembic/versions` | Database schema migrations |

### 10.3 Infrastructure

The Docker Compose stack includes:

| Service | Role |
| --- | --- |
| `postgres` | Relational metadata database |
| `minio` | S3-compatible object storage for file bytes |
| `redis` | Worker and async coordination |
| `opensearch` | Search and indexing backend |
| `api` | FastAPI backend |
| `nginx` | Serves built frontend and proxies API traffic |
| `celery` | Background worker |
| `traefik` | Edge routing service |
| `prometheus` | Metrics collection |
| `grafana` | Metrics dashboards |
| `keycloak` | Optional identity provider |

## 11. Data Relationship Model

### 11.1 High-Level Relationship Summary

| Entity | Related entities | Meaning |
| --- | --- | --- |
| User | Workspaces, files, folders, versions, comments, audit entries, API tokens, groups, stars | A person or API identity that performs actions |
| Workspace | Owner user, folders, metadata fields, retention categories, memberships | Top-level collaboration and policy boundary |
| Folder | Workspace, parent folder, child folders, files, creator | Hierarchical container for documents |
| FileRecord | Folder, uploader, current version, versions, metadata values, tags, stars, legal holds | Business record for a document |
| FileVersion | FileRecord, creator, restored source version | Physical version stored in MinIO |
| ResourcePermission | User or group subject, workspace/folder/file resource, grantor | Explicit access grant |
| Group | Members, workspace memberships, permissions | Access management collection |
| MetadataField | Workspace, metadata values | Definition of structured file metadata |
| MetadataValue | FileRecord, MetadataField | Actual metadata value on a file |
| RetentionCategory | Workspace, files, disposition records | Retention rule definition |
| LegalHold | FileRecord, placing user | Preservation lock on a file |
| DispositionRecord | FileRecord, retention category, approving users | Disposal workflow state and certificate |
| DataProtectionPolicy | File resource, creating user | File-level preview/download restrictions |
| AuditEntry | User, resource identifiers | Historical record of important actions |
| UploadSession | Folder, creating user | Chunked upload state |
| UploadRequest | Folder, creating user | Public upload link state |
| ApiToken | User | Integration credential |
| WebhookEndpoint | User, deliveries | Outbound integration target |
| WebhookDelivery | Webhook endpoint | Delivery attempt and result |
| ImportExportJob | Workspace, creating user | Long-running import or export work |
| BackupJob | Requesting user, optional source backup | Backup or restore operation |
| SyncDevice | User | Registered sync client |
| SyncEvent | User, device, resource identifiers | Incremental change stream |

### 11.2 Entity Relationship Diagram

```mermaid
erDiagram
    USERS ||--o{ WORKSPACES : owns
    USERS ||--o{ FOLDERS : creates
    USERS ||--o{ FILE_RECORDS : uploads
    USERS ||--o{ FILE_VERSIONS : creates
    USERS ||--o{ COMMENTS : writes
    USERS ||--o{ AUDIT_ENTRIES : performs
    USERS ||--o{ API_TOKENS : owns
    USERS ||--o{ GROUP_MEMBERS : joins
    USERS ||--o{ FILE_STARS : stars
    USERS ||--o{ SYNC_DEVICES : registers

    WORKSPACES ||--o{ FOLDERS : contains
    WORKSPACES ||--o{ METADATA_FIELDS : defines
    WORKSPACES ||--o{ RETENTION_CATEGORIES : defines
    WORKSPACES ||--o{ WORKSPACE_MEMBERS : grants
    WORKSPACES ||--o{ IMPORT_EXPORT_JOBS : scopes

    FOLDERS ||--o{ FOLDERS : nests
    FOLDERS ||--o{ FILE_RECORDS : contains
    FOLDERS ||--o{ UPLOAD_SESSIONS : receives
    FOLDERS ||--o{ UPLOAD_REQUESTS : receives

    FILE_RECORDS ||--o{ FILE_VERSIONS : has
    FILE_RECORDS ||--o{ METADATA_VALUES : stores
    FILE_RECORDS ||--o{ COMMENTS : has
    FILE_RECORDS ||--o{ LEGAL_HOLDS : protects
    FILE_RECORDS ||--o{ FILE_STARS : has
    FILE_RECORDS ||--o{ INDEXING_JOBS : indexes
    FILE_RECORDS ||--o{ DISPOSITION_RECORDS : disposes
    FILE_RECORDS }o--o{ TAGS : labels

    METADATA_FIELDS ||--o{ METADATA_VALUES : receives
    RETENTION_CATEGORIES ||--o{ FILE_RECORDS : classifies
    RETENTION_CATEGORIES ||--o{ DISPOSITION_RECORDS : drives

    GROUPS ||--o{ GROUP_MEMBERS : includes
    GROUPS ||--o{ WORKSPACE_MEMBERS : grants

    WEBHOOK_ENDPOINTS ||--o{ WEBHOOK_DELIVERIES : sends
    BACKUP_JOBS ||--o{ BACKUP_JOBS : restores_from
    SYNC_DEVICES ||--o{ SYNC_EVENTS : emits
```

### 11.3 Data Storage Split

DocuVault separates binary content from relational data:

| Data type | Storage location |
| --- | --- |
| File bytes | MinIO object storage |
| File metadata | PostgreSQL `file_records` and related tables |
| File version object key | PostgreSQL `file_versions.storage_key` |
| Users and auth metadata | PostgreSQL |
| Permissions and groups | PostgreSQL |
| Tags and metadata values | PostgreSQL |
| Audit, notifications, webhooks, jobs | PostgreSQL |
| Search index and extracted text support | OpenSearch and indexing job records |
| Background job coordination | Redis and Celery |
| Metrics | Prometheus scrape endpoint and Prometheus storage |

This split matters because a file is not just one record. It is a set of related records plus an object in MinIO.

### 11.4 Permission Inheritance

Ordinary effective permission is calculated from multiple sources:

- Workspace ownership.
- Workspace memberships for users or groups.
- Explicit resource permissions on a workspace.
- Folder ownership.
- Explicit permissions on the folder and its ancestors.
- File ownership.
- Explicit permissions on the file.
- Permissions inherited from the containing folder.

The backend keeps the highest permission level found.

Named document actions are evaluated separately. Global roles can manage existing uploads, Assistant Masters can manage station-matched estate uploads, and traversal-only access exposes only the ancestors needed for navigation. This overlay does not become an ordinary permission and therefore does not authorize new upload, ownership transfer, or estate-workflow changes.

Example:

1. A user is a member of the Finance group.
2. Finance has `viewer` access on a workspace.
3. The user receives direct `editor` access on one folder.
4. The user receives direct `downloader` access on a specific file.
5. For that file, the strongest applicable level is `editor` if inherited from the folder, unless another direct or inherited grant is stronger.

### 11.5 Governance Interaction Model

Governance is layered:

```mermaid
flowchart TD
    A[File record] --> B[Retention category]
    A --> C[Legal holds]
    B --> D[Disposition candidate]
    C --> E{Active hold?}
    E -->|Yes| F[Block normal disposal]
    E -->|No| G[Allow disposition review]
    D --> H[Approve or reject]
    H --> I[Complete action]
    I --> J[Disposition certificate]
```

Retention defines when a file should be reviewed or disposed. Legal holds override normal disposal. Disposition records preserve the review and completion trail.

### 11.6 Data Protection Interaction Model

Data protection is separate from permission:

```mermaid
flowchart TD
    A[User can view file?] -->|No| B[Deny access]
    A -->|Yes| C[Check data protection policy]
    C --> D{Downloads disabled?}
    C --> E{Previews disabled?}
    D -->|Yes| F[Block download]
    D -->|No| G[Allow download if permission is sufficient]
    E -->|Yes| H[Block preview]
    E -->|No| I[Allow preview if permission is sufficient]
```

This means visibility does not automatically mean every file action is allowed.

## 12. Feature-to-Data Map

| Feature | Primary data tables or records | Primary API group |
| --- | --- | --- |
| Login and registration | `users` | `/api/v1/auth` |
| Workspaces | `workspaces`, `workspace_members` | `/api/v1/workspaces` |
| Folders | `folders` | `/api/v1/folders` |
| Files | `file_records`, `file_versions` | `/api/v1/files` |
| Large uploads | `upload_sessions` | `/api/v1/uploads` |
| Public upload links | `upload_requests` | `/api/v1/upload-requests` |
| Starred files | `file_stars` | `/api/v1/files/*/star` |
| Sharing | `resource_permissions`, `groups`, `group_members` | `/api/v1/permissions` |
| Search | `saved_searches`, file records, index data | `/api/v1/search` |
| Metadata | `metadata_fields`, `metadata_values` | `/api/v1/metadata` |
| Tags | `tags`, `file_tags` | `/api/v1/tags` |
| Comments | `comments` | `/api/v1/comments` |
| Notifications | `notifications` | `/api/v1/notifications` |
| Activity | comments and audit-style activity records | `/api/v1/activity` |
| Lifecycle | lifecycle fields on `file_records` and file versions | `/api/v1/lifecycle` |
| Governance | `retention_categories`, `legal_holds` | `/api/v1/governance` |
| Disposition | `disposition_records` | `/api/v1/disposition` |
| Data protection | `data_protection_policies` | `/api/v1/data-protection` |
| Security quarantine | scan fields on `file_versions` | `/api/v1/security` |
| Audit | `audit_entries` | `/api/v1/audit` |
| Storage quotas | `storage_quotas`, file sizes | `/api/v1/storage` |
| Reports | summarized operational data | `/api/v1/reports` |
| API tokens | `api_tokens` | `/api/v1/api-tokens` |
| Webhooks | `webhook_endpoints`, `webhook_deliveries` | `/api/v1/webhooks` |
| Import and export | `import_export_jobs` | `/api/v1/imports`, `/api/v1/exports` |
| Sync | `sync_devices`, `sync_events` | `/api/v1/sync` |
| Backups | `backup_jobs` | `/api/v1/backups` |

## 13. API Reference by Area

This section lists the API groups exposed by the backend. Use `/docs` for exact request and response schemas.

### 13.1 Auth

Base path: `/api/v1/auth`

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/register` | Create a user |
| POST | `/login` | Issue an access token and set the refresh-token cookie |
| POST | `/refresh` | Rotate the refresh-token cookie and issue a new access token |
| GET | `/me` | Get current user |
| POST | `/logout` | Logout |

### 13.2 Users

Base path: `/api/v1/users`

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/me` | Get current user |
| PATCH | `/me` | Update current user |
| GET | `` | List users |
| GET | `/search` | Search users |
| GET | `/admin-summary` | Admin user counts |
| DELETE | `/{user_id}` | Delete or deactivate user |

### 13.2.1 Business RBAC and Stations

Base path: `/api/v1/rbac`

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/stations` | List the authoritative Region / Office station catalog |
| PUT | `/users/{user_id}/stations` | Transactionally replace an active user's complete station assignment set; requires `roles.assign` |
| GET | `/roles` | List business roles |
| POST | `/users/{user_id}/roles` | Assign a business role |
| DELETE | `/users/{user_id}/roles/{role_slug}` | Remove a business role |

### 13.3 Workspaces

Base path: `/api/v1/workspaces`

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `` | Create workspace |
| GET | `` | List workspaces |
| GET | `/{workspace_id}` | Get workspace |
| PATCH | `/{workspace_id}` | Update workspace |
| DELETE | `/{workspace_id}` | Delete workspace |

### 13.4 Folders

Base path: `/api/v1/folders`

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `` | List root folder contents by workspace |
| POST | `` | Create folder |
| POST | `/ensure-path` | Create missing folder path |
| GET | `/trash` | List trashed folders |
| GET | `/{folder_id}` | Get folder |
| GET | `/{folder_id}/contents` | List folder contents |
| GET | `/{folder_id}/tree` | Get folder tree |
| GET | `/{folder_id}/breadcrumb` | Get breadcrumb path |
| PATCH | `/{folder_id}` | Rename or update folder |
| POST | `/{folder_id}/move` | Move folder |
| POST | `/{folder_id}/transfer-ownership` | Transfer folder ownership |
| DELETE | `/{folder_id}` | Soft delete folder |
| POST | `/{folder_id}/restore` | Restore folder |
| DELETE | `/{folder_id}/permanent` | Permanently delete folder |

### 13.5 Files

Base path: `/api/v1/files`

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/upload` | Upload file |
| GET | `/starred` | List starred files |
| POST | `/{file_id}/star` | Star file |
| DELETE | `/{file_id}/star` | Unstar file |
| GET | `/trash` | List trashed files |
| GET | `/shared-with-me` | List shared files |
| GET | `/barcode/{barcode_value}` | Find file by barcode |
| DELETE | `/{file_id}/permanent` | Permanently delete file |
| POST | `/{file_id}/transfer-ownership` | Transfer file ownership |
| GET | `/{file_id}` | Download file |
| GET | `/{file_id}/info` | Get file metadata |
| GET | `/{file_id}/barcode` | Get file barcode |
| POST | `/{file_id}/barcode` | Assign file barcode |
| GET | `/{file_id}/versions` | List versions |
| POST | `/{file_id}/versions` | Upload new version |
| POST | `/{file_id}/restore/{version_id}` | Restore version |
| PATCH | `/{file_id}` | Rename or update file |
| POST | `/{file_id}/move` | Move file |
| DELETE | `/{file_id}` | Soft delete file |
| POST | `/{file_id}/restore` | Restore file |
| GET | `/{file_id}/preview` | Get preview metadata |
| GET | `/{file_id}/preview/content` | Get preview content |

### 13.6 Upload Sessions

Base path: `/api/v1/uploads`

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/sessions` | Create chunked upload session |
| GET | `/sessions/{session_id}` | Get session |
| POST | `/sessions/{session_id}/chunks/{chunk_index}` | Upload chunk |
| POST | `/sessions/{session_id}/complete` | Complete upload |

### 13.7 Upload Requests

Base path: `/api/v1/upload-requests`

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `` | Create upload request |
| GET | `` | List upload requests |
| DELETE | `/{request_id}` | Disable upload request |
| GET | `/public/{token}` | Public request details |
| POST | `/public/{token}/upload` | Public file upload |

### 13.8 Search

Base path: `/api/v1/search`

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `` | Search files |
| POST | `/saved` | Create saved search |
| GET | `/saved` | List saved searches |
| PATCH | `/saved/{saved_search_id}` | Update saved search |
| DELETE | `/saved/{saved_search_id}` | Delete saved search |

### 13.9 Metadata

Base path: `/api/v1/metadata`

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `` | List metadata fields |
| POST | `` | Create metadata field |
| GET | `/{field_id}` | Get metadata field |
| PATCH | `/{field_id}` | Update metadata field |
| DELETE | `/{field_id}` | Delete metadata field |
| GET | `/files/{file_id}` | List file metadata values |
| POST | `/values` | Set metadata value |
| DELETE | `/values/{value_id}` | Delete metadata value |

### 13.10 Permissions and Groups

Base path: `/api/v1/permissions`

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `` | Grant permission |
| GET | `/{resource_type}/{resource_id}` | List permissions |
| DELETE | `/{permission_id}` | Revoke permission |
| GET | `/groups` | List groups |
| POST | `/groups` | Create group |
| GET | `/groups/{group_id}/members` | List members |
| POST | `/groups/{group_id}/members` | Add member |
| DELETE | `/groups/{group_id}/members/{user_id}` | Remove member |
| DELETE | `/groups/{group_id}` | Delete group |

### 13.11 Governance, Lifecycle, Disposition, and Data Protection

| Area | Base path | Key operations |
| --- | --- | --- |
| Governance | `/api/v1/governance` | Retention categories and legal holds |
| Lifecycle | `/api/v1/lifecycle` | File state, retention settings, version pruning |
| Disposition | `/api/v1/disposition` | Generate, queue, approve, reject, complete, certificate |
| Data protection | `/api/v1/data-protection` | Get and update file policies |

### 13.12 Operations and Integrations

| Area | Base path | Key operations |
| --- | --- | --- |
| Audit | `/api/v1/audit` | Search audit entries, export CSV |
| Storage | `/api/v1/storage` | Summary and quota CRUD |
| Reports | `/api/v1/reports` | Operational reports and CSV export |
| API tokens | `/api/v1/api-tokens` | Create, list, revoke tokens |
| Webhooks | `/api/v1/webhooks` | Endpoint CRUD, test, delivery list, retry |
| Imports | `/api/v1/imports` | Create and get import jobs |
| Exports | `/api/v1/exports` | Create, get, and download export jobs |
| Sync | `/api/v1/sync` | Devices, events, changes, conflicts |
| Backups | `/api/v1/backups` | Backup jobs and restore jobs |
| System | `/api/v1/system` | Health |

## 14. Typical End-to-End Data Flows

### 14.1 Login Flow

```mermaid
sequenceDiagram
    participant User
    participant Frontend
    participant API
    participant Database

    User->>Frontend: Enters email and password
    Frontend->>API: POST /api/v1/auth/login
    API->>Database: Find user and verify password hash
    Database-->>API: User record
    API-->>Frontend: Access token + HttpOnly refresh cookie
    Frontend->>API: GET /api/v1/auth/me
    API-->>Frontend: Current user profile
    Frontend-->>User: Opens protected application shell
```

### 14.2 Standard File Upload Flow

```mermaid
sequenceDiagram
    participant User
    participant Frontend
    participant API
    participant MinIO
    participant Database

    User->>Frontend: Selects file
    Frontend->>API: POST /api/v1/files/upload
    API->>MinIO: Store object bytes
    API->>Database: Create file record and version
    API->>Database: Save metadata values when supplied
    API-->>Frontend: Upload response
    Frontend-->>User: Shows file in folder
```

### 14.3 Large File Upload Flow

```mermaid
sequenceDiagram
    participant Frontend
    participant API
    participant Database
    participant MinIO

    Frontend->>API: POST /api/v1/uploads/sessions
    API->>Database: Create upload session
    loop For each chunk
        Frontend->>API: POST /sessions/{id}/chunks/{index}
        API->>Database: Mark chunk uploaded
    end
    Frontend->>API: POST /sessions/{id}/complete
    API->>MinIO: Store assembled file
    API->>Database: Create file record and version
    API-->>Frontend: Completed upload response
```

### 14.4 Sharing Flow

```mermaid
sequenceDiagram
    participant Owner
    participant Frontend
    participant API
    participant Database
    participant Recipient

    Owner->>Frontend: Opens Share dialog
    Frontend->>API: Search users or list groups
    API-->>Frontend: Share target options
    Owner->>Frontend: Chooses permission level
    Frontend->>API: POST /api/v1/permissions
    API->>Database: Store resource permission
    Recipient->>Frontend: Opens Shared with Me
    Frontend->>API: GET /api/v1/files/shared-with-me
    API-->>Frontend: Accessible shared files
```

### 14.5 Public Upload Request Flow

```mermaid
sequenceDiagram
    participant User
    participant Frontend
    participant API
    participant ExternalUploader
    participant Database
    participant MinIO

    User->>Frontend: Creates upload request for folder
    Frontend->>API: POST /api/v1/upload-requests
    API->>Database: Store token hash and settings
    API-->>Frontend: Public upload URL
    User->>ExternalUploader: Sends URL
    ExternalUploader->>Frontend: Opens /upload-request/:token
    Frontend->>API: GET /api/v1/upload-requests/public/{token}
    API-->>Frontend: Public request info
    ExternalUploader->>Frontend: Chooses file
    Frontend->>API: POST /public/{token}/upload
    API->>Database: Validate token, expiry, and max uses
    API->>MinIO: Store object bytes
    API->>Database: Create file record and increment use count
```

## 15. Operational Setup

### 15.1 Full Stack Startup

From the `docuvault` directory:

```bash
cp .env.example .env
docker compose up -d --wait
```

### 15.2 Development Startup with Live Reloading

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --wait
```

### 15.3 Frontend Commands

From `frontend`:

```bash
npm run dev
npm run build
npm run preview
```

### 15.4 Backend Tests

Backend tests live under:

```text
backend/tests
```

The project uses pytest, pytest-asyncio, and SQLite support for tests.

## 16. Configuration Reference

Important backend environment variables:

| Variable | Purpose | Typical local value |
| --- | --- | --- |
| `DATABASE_URL` | Async SQLAlchemy database URL | `postgresql+asyncpg://docuvault:docuvault@postgres:5432/docuvault` |
| `REDIS_URL` | Redis URL | `redis://redis:6379/0` |
| `MINIO_ENDPOINT` | MinIO service endpoint | `minio:9000` |
| `MINIO_ACCESS_KEY` | MinIO access key | `docuvault` |
| `MINIO_SECRET_KEY` | MinIO secret key | `docuvaultsecret` |
| `MINIO_BUCKET` | Object bucket name | `docuvault` |
| `OPENSEARCH_ENDPOINT` | Search service endpoint | `opensearch:9200` |
| `JWT_SECRET_KEY` | Token signing secret | Replace in real deployments |
| `JWT_ALGORITHM` | Token signing algorithm | `HS256` |
| `JWT_EXPIRATION_MINUTES` | Access token lifetime | `30` in compose, `1440` default in settings |
| `API_V1_PREFIX` | API prefix | `/api/v1` |

Frontend API base URL:

| Variable | Purpose |
| --- | --- |
| `VITE_API_URL` | Optional base URL for API calls. If unset, frontend calls relative paths. |

## 17. Security Model

### 17.1 Authentication

Users authenticate through email and password. Passwords are stored as hashes. Successful login returns tokens.

API tokens are hashed before storage and can be revoked or expired.

### 17.2 Authorization

Authorization combines:

- User role.
- Workspace ownership.
- Workspace membership.
- Group membership.
- Explicit resource permissions.
- Folder ancestor permissions.
- File ownership.
- Named global-role and Assistant Master station actions for existing uploaded documents.

The named-action overlay is deliberately narrower than ordinary owner access. Only System Administrator can permanently delete. Automatic role/station access cannot transfer ownership, upload a new file, restore a historical version, mutate barcode/tag/metadata fields, change estate workflow state, or bypass legal holds, quarantine, lifecycle, retention, or data-protection policy.

### 17.3 Data Protection and Quarantine

Authorization decides whether a user can access a resource. Data protection can still block preview or download. Quarantine can isolate unsafe versions.

### 17.4 Auditability

Important actions should be recorded as audit entries. Administrators can search and export the audit log.

## 18. Troubleshooting

### 18.1 User Cannot Log In

Check:

- User email and password.
- Whether the user is active.
- API service health at `/health`.
- Database readiness at `/ready`.
- Browser console for 401 responses.

### 18.2 User Is Sent Back to Login

The frontend redirects to `/login` when a protected API call returns 401. Authentication-form 401 responses are displayed on the current login or password-change screen instead. Common causes of a protected-request redirect include:

- Expired access token.
- Invalid or missing in-memory access token.
- Backend JWT secret changed.
- API token revoked or expired.

### 18.3 Files Do Not Upload

Check:

- Destination folder exists.
- User has sufficient permission.
- Required metadata was supplied.
- API service is healthy.
- MinIO bucket exists and is reachable.
- File size and chunked upload session state for large files.
- Browser network tab for API error details.

### 18.4 Preview Does Not Load

Check:

- File type is image or PDF.
- Data protection policy does not disable previews.
- User has permission to view the file.
- Preview content endpoint response.
- MinIO object availability.

### 18.5 Download Is Blocked

Check:

- User permission level.
- Data protection policy.
- File deletion state.
- File version storage key exists in MinIO.

### 18.6 Search Results Are Missing

Check:

- Query filters.
- File permissions.
- Indexing job status.
- OpenSearch service health.
- Whether the file has been indexed.

### 18.7 Admin Pages Are Missing

Admin navigation appears only when the current user's role is `admin`.

### 18.8 Public Upload Link Fails

Check:

- Upload request is active.
- Token is correct.
- Expiry date has not passed.
- Max-use count has not been reached.
- Destination folder still exists.

### 18.9 Worker Jobs Do Not Complete

Check:

- Celery worker container is running.
- Redis is healthy.
- Database is reachable.
- MinIO is reachable for backup, import, export, and file tasks.
- Job status and error fields in the relevant job record.

## 19. Glossary

| Term | Meaning |
| --- | --- |
| API token | Long-lived integration credential created by a user |
| Audit entry | Historical record of an important action |
| Data protection policy | File-level rule that can disable preview or download |
| Disposition | Review and execution workflow for retention-driven disposal |
| File record | Metadata identity of a document |
| File version | Physical version of file content stored in MinIO |
| Group | Collection of users used for permission grants |
| Legal hold | Preservation control that blocks normal disposal |
| Metadata field | Definition of a structured business field |
| Metadata value | A file's value for a metadata field |
| Retention category | Rule defining how long records should be kept and what action applies |
| Soft delete | Delete state where an item is in Trash and can be restored |
| Upload request | Public tokenized link that allows external upload into a folder |
| Workspace | Top-level collaboration and policy boundary |

## 20. Quick Reference

### End Users

- Use My Files for normal document work.
- Right-click files or folders for Open, Download, Share, Rename, Move, Delete, and upload request actions.
- Use Search for discovery and saved searches.
- Use Starred for personal shortcuts.
- Use Trash for recovery.
- Open the preview pane for details, metadata, versions, activity, comments, lifecycle, legal holds, barcode, and data protection.

### Administrators

- Use Groups and Permissions for access management.
- Use Metadata to standardize file classification.
- Use Governance, Lifecycle, Legal Holds, and Disposition for records management.
- Use Audit, Reports, Storage, Security, and System Health for operational control.
- Use Backups, Import / Export, and Sync Devices for data movement and resilience.

### Developers

- Use Developer to create and revoke API tokens.
- Use Webhooks to send events to external systems.
- Use `/docs` for exact OpenAPI schemas.
- Use the API groups listed in this manual as the integration map.
- Remember that file bytes live in MinIO while metadata and relationships live in PostgreSQL.
