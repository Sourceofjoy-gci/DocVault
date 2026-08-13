# DocuVault Application Guide

DocuVault is a self-hosted enterprise document repository for storing, organizing, searching, sharing, governing, and auditing files. It combines a React web application with a FastAPI backend, PostgreSQL metadata storage, MinIO object storage, Redis background coordination, OpenSearch indexing, and optional monitoring and identity services.

The application is designed around a Google Drive-style file experience with enterprise controls layered around it: permissions, metadata, retention, legal holds, audit trails, storage quotas, API tokens, webhooks, backup jobs, and administrative reporting.

## Who Uses DocuVault

DocuVault has three main user groups:

- End users upload, browse, preview, download, share, tag, comment on, and recover documents.
- Administrators configure governance, metadata, security, indexing, storage, reports, backups, sync devices, groups, and system health.
- Developers and integrators use API tokens, webhooks, import/export jobs, and the documented REST API to connect DocuVault with other systems.

The frontend protects most pages behind authentication. Public upload request links are the exception: they allow outside users to upload files into a controlled folder without signing in.

## Main Navigation

After login, the application opens into the protected DocuVault shell. The sidebar exposes the primary work areas:

- My Files: the main document library.
- Shared with Me: files shared with the current user.
- Starred: files the user has marked for quick access.
- Trash: soft-deleted files and folders that can be restored; only a System Administrator can permanently remove them.
- Developer: API token management.
- Webhooks: outbound event delivery configuration.

Admins also see an Admin section:

- Console
- Groups
- Metadata
- Governance
- Storage
- Indexing
- Security
- Audit
- Data Protection
- Disposition
- Import / Export
- Devices
- Reports
- System Health
- Backups

The top bar contains global search and notifications.

## Authentication and Accounts

DocuVault supports local registration and login in development. Production disables public registration by default. The backend returns a short-lived access token held only in browser memory and keeps the rotated refresh credential in a scoped HttpOnly cookie backed by a revocable server-side session.

When an API request receives a 401 response, the frontend clears stored credentials and returns the user to the login page. The user profile is available through the authenticated account APIs, and administrators can search users and view user summaries.

Local development credentials are documented in the project README:

- No default administrator exists. An operator must use the audited one-time production bootstrap procedure and replace its temporary password on first login.
- MinIO Console: `docuvault` / `docuvaultsecret`
- Grafana: `admin` / `admin`
- Keycloak: `admin` / `admin123`, when the optional Keycloak service is enabled

## Workspaces, Folders, and Files

DocuVault organizes content into workspaces, folders, and file records.

A workspace is the top-level collaboration boundary. Folders live inside workspaces and can be nested. Files live inside folders and store metadata in PostgreSQL while the binary content is stored in MinIO.

The My Files view lets users work with this hierarchy:

- Browse root folders and nested folder contents.
- Create folders.
- Upload files into a folder.
- Navigate with breadcrumbs.
- Move files and folders.
- Rename files and folders.
- Transfer ownership.
- Delete items into trash.
- Restore deleted items.
- Permanently delete trashed items when signed in as a System Administrator.

Folder APIs return paginated contents so the UI can load file and folder lists without fetching the entire repository at once.

## Uploading Documents

DocuVault supports several upload paths.

Standard uploads send a file directly to `/api/v1/files/upload`. The frontend attaches the destination folder, upload progress handling, optional metadata values, and a ZIP handling mode. ZIP files can be kept as normal archives or extracted, depending on the selected upload mode.

Large uploads use resumable upload sessions:

1. The client creates an upload session with file name, MIME type, size, folder, chunk count, chunk size, and optional metadata.
2. The client uploads chunks one at a time.
3. The client completes the session.
4. The backend assembles and records the completed file.

This design allows large files to be uploaded more reliably than a single request.

Public upload requests provide a controlled external intake workflow. An authenticated user creates an upload request for a folder, optionally with a title, expiry time, and max-use limit. The generated public token can be shared with someone outside DocuVault. The recipient opens `/upload-request/:token` and uploads a file without logging in. The backend validates the token, usage limit, and expiry before accepting the upload.

## Previewing and Downloading

Files can be downloaded through the file download endpoint. The UI also supports preview flows:

- File metadata is loaded through the file info endpoint.
- Preview metadata is loaded through the preview endpoint.
- Previewable content is fetched through a preview content endpoint.

Data protection settings can disable downloads or previews for a specific file. When those policies are active, the backend can block access even if the file is otherwise visible.

## Search and Discovery

DocuVault includes global search and advanced search.

Users can search from the top bar, which routes to the Search page with a query string. The search API supports filters such as:

- Query text
- File type
- Owner
- Workspace
- Folder
- Tags
- Size range
- Date range
- Pagination
- Sorting

The application also supports saved searches. A saved search stores a name, query, and filter set. Users can create, update, list, and delete saved searches.

OpenSearch is included in the Docker stack for indexing and retrieval. OCR indexing jobs can be created for files, and administrators can monitor indexing jobs from the Indexing admin area.

## Tags and Metadata

DocuVault supports two complementary classification systems.

Tags are lightweight labels. Users can list tags, create tags, attach tags to files, remove tags from files, and view a file's assigned tags.

Metadata fields are structured administrative definitions. Admins can create fields with a name, field type, required flag, optional workspace scope, and optional validation rules. Users or workflows can then set metadata values on files.

Metadata is useful when the repository needs consistent business fields such as department, client, invoice number, document class, retention class, or review status.

## Sharing and Permissions

DocuVault uses explicit resource permissions for workspaces, folders, and files. Permissions can be granted to users or groups.

The permissions system supports:

- Listing permissions on a resource.
- Granting a permission to a user or group.
- Revoking a permission.
- Creating groups.
- Adding and removing group members.
- Deleting groups.

The Shared with Me page lists files shared with the current user. The Share dialog and Permissions panel provide the UI for managing access on individual resources.

Ownership transfer is separate from sharing. Files and folders can be reassigned to another owner when responsibility moves from one user to another.

## Role- and Station-Based Document Access

Ordinary ownership, workspace membership, group membership, explicit sharing, and folder inheritance continue to control repository access. An action-aware overlay adds these approved scopes for existing uploaded documents:

- System Administrator, Master, and Deputy Master can discover, preview, download, upload versions, rename, move, share, trash, and restore uploaded documents across the platform.
- System Administrator alone can permanently delete files and folders. Legal holds, quarantine, lifecycle, retention, and data-protection restrictions remain effective.
- Assistant Master receives the approved management actions inside assigned Region / Office estate roots and their descendants. The available stations are Mbabane, Manzini, Nhlangano, Siteki, Lobamba, Siphofaneni, Simunye, Hlathikhulu, and Pigg's Peak, and multiple stations can be assigned.
- Blank or invalid estate station metadata grants no automatic Assistant Master access. Existing creator or explicit individual access remains available so an authorized user can correct the metadata.
- Explicit shares remain usable outside station scope and appear in Shared with Me. Automatic role or station access does not grant ownership transfer, new-file upload, version restore, barcode/tag/metadata changes, or estate-workflow mutations.

System Administrators manage station assignments from **Admin > Users**. Select an active user, choose the complete set under **Station Assignments**, and select **Save Station Assignments**. Assignments affect automatic access only while the user has the Assistant Master role; removing an assignment takes effect on the next request.

## Collaboration

DocuVault includes document-level collaboration features:

- Comments can be added to files.
- File activity can be listed to show recent file-related events.
- Notifications appear in the top bar.
- Notifications can be marked as read.

These features give users a basic collaboration layer around stored documents without turning DocuVault into a chat system.

## Versions and Lifecycle

Each file can have versions. Users can:

- List versions for a file.
- Upload a new version.
- Restore a previous version.
- Prune older versions according to lifecycle rules.

Lifecycle state is managed separately from the raw file record. The lifecycle API can read a file's lifecycle state, update state, update retention settings, and prune versions.

Retention can be configured with:

- A retention category.
- Version retention count.
- Version retention age in days.

This allows DocuVault to keep files and versions according to business or compliance rules instead of treating every file as permanent by default.

## Governance and Legal Holds

Governance features are managed from the admin area and file panels.

Retention categories define how long records should be kept and what disposal action applies when they expire. Admins can create, update, list, and delete retention categories.

Legal holds prevent normal disposal for files that must be preserved. Admins can:

- List legal holds.
- Place a legal hold on a file with a reason.
- View legal holds for a file.
- Release a legal hold.

Together, retention categories and legal holds create the foundation for compliant document lifecycle management.

## Disposition

Disposition is the workflow for reviewing and completing retention-driven disposal actions.

The disposition API can:

- Generate disposition candidates.
- List the disposition queue.
- Approve a disposition item.
- Reject a disposition item.
- Complete a disposition item with an action and reason.
- Produce a disposition certificate.

The Admin Disposition page is where administrators review pending disposal work and preserve evidence of completed actions.

## Data Protection

Data protection policies can be attached to individual files. A file policy can disable downloads, disable previews, and store a reason.

This gives administrators a targeted way to restrict sensitive files without removing them from the repository or changing broader permissions. A user may still be able to see that a file exists while specific actions on the file are blocked.

## Security and Quarantine

The Admin Security area exposes quarantine workflows for file versions.

Administrators can:

- View quarantined versions.
- Quarantine a version.
- Release a quarantined version.
- Delete a quarantined version.

This is useful when a file version is suspected to be unsafe or should not be available until reviewed.

## Audit Trail

DocuVault records audit entries for important actions. Administrators can search the audit log by:

- User
- Action
- Resource type
- Resource ID
- Date range
- Offset and limit

The audit log can also be exported as CSV. This supports compliance reviews, incident investigation, and operational reporting.

## Storage Management

DocuVault tracks storage usage and quotas.

The storage admin area can show a storage summary and manage quotas. Quotas can be scoped by type and optional scope ID, with limits stored in bytes. Administrators can create, update, and delete quotas.

Binary content is stored in MinIO. Metadata, relationships, audit records, and governance records are stored in PostgreSQL.

## Reports

The Reports admin area exposes several operational reports:

- Usage
- Sharing
- Audit
- Retention
- Search
- Storage
- User activity

Reports can be exported as CSV. The report APIs are separate from the raw audit and storage APIs so the frontend can present summarized information without every page reimplementing report logic.

## Import, Export, and Backups

DocuVault has three separate administrative job systems for moving or preserving data.

Import jobs pull content from a source URI into a workspace. Export jobs package workspace content into a selected format and expose a download endpoint when complete.

Backup jobs preserve DocuVault data. A backup can include MinIO content. Restore jobs can be created from previous backups, with options such as dry-run behavior and restore target.

These jobs are modeled separately from ordinary file operations because they can be long-running and operationally sensitive.

## Sync Devices

The sync APIs support registered devices and incremental change retrieval.

A device registration includes:

- Name
- Platform
- Selective sync settings
- Bandwidth preference
- Offline enabled flag

Devices can be updated or revoked. Clients can request changes since a revision number. This creates the backend foundation for offline or desktop sync clients.

## Developer Features

The Developer page manages API tokens. Tokens have a name, scopes, and optional expiration. Users can list tokens, create new tokens, and revoke existing tokens.

API tokens allow external systems to access DocuVault without using an interactive browser login. Scopes should be kept narrow for the integration being built.

## Webhooks

Webhooks let DocuVault send event notifications to external systems.

Webhook configuration includes:

- Target URL
- Event list
- Optional secret
- Active flag

Administrators can create, update, delete, and test webhooks. Delivery records can be listed, and failed deliveries can be retried.

Webhooks are useful for integrations such as downstream indexing, workflow automation, compliance monitoring, notifications, and line-of-business systems.

## System Health and Monitoring

The backend exposes health, readiness, and metrics endpoints:

- `/health` reports whether the API process is alive.
- `/ready` checks database and MinIO connectivity.
- `/metrics` exposes Prometheus metrics.

The Docker stack includes Prometheus and Grafana. Prometheus scrapes metrics, and Grafana provides dashboards. The backend defines HTTP request counters, latency histograms, and active file gauges.

The Admin System Health page calls the system health API for application-level status.

## Architecture Overview

DocuVault is split into frontend, backend, worker, and infrastructure services.

The frontend is a React and Vite application. It uses React Router for pages, TanStack Query for server state, and Axios for API calls. The central API client attaches bearer tokens and redirects to login when authentication fails.

The backend is a FastAPI application. Versioned routes live under `/api/v1`. SQLAlchemy models represent users, workspaces, folders, files, versions, permissions, metadata, retention, legal holds, notifications, webhooks, backups, sync devices, and audit entries.

The worker service runs Celery for background jobs. Redis supports asynchronous coordination. PostgreSQL stores application records. MinIO stores uploaded file bytes. OpenSearch supports search and indexing. Nginx serves the built frontend and proxies API traffic in the Docker deployment.

The default Docker Compose stack includes:

- `postgres`: relational metadata store.
- `minio`: object storage for file binaries.
- `redis`: worker and task coordination.
- `opensearch`: search and indexing backend.
- `api`: FastAPI backend.
- `nginx`: frontend web server.
- `celery`: background worker.
- `traefik`: edge routing service.
- `prometheus`: metrics collection.
- `grafana`: metrics dashboarding.
- `keycloak`: optional identity provider profile.

## How a Typical File Flow Works

1. A user logs in and receives an access token.
2. The frontend stores the token and sends it with API requests.
3. The user opens My Files and selects a workspace or folder.
4. The frontend requests folder contents from the backend.
5. The user uploads a file.
6. The backend stores the file bytes in MinIO and metadata in PostgreSQL.
7. The backend creates related records such as file versions, tags, metadata values, audit events, and indexing jobs as needed.
8. The file appears in the folder list.
9. The user can preview, download, share, comment, tag, star, move, rename, or delete the file depending on permissions and data protection policy.
10. Admin workflows can later apply retention, legal holds, quarantine, disposition, audit review, backup, or export actions.

## How Permissions Affect Access

Most operations require authentication. Beyond that, access is controlled by resource permissions, ownership, group membership, and administrative role.

The system distinguishes ordinary resource permissions, automatic role/station document actions, and operational controls. A user might be able to view a file through any one of the first two layers, while a data protection policy can still disable preview or download. A legal hold can stop disposal even if the retention period has expired. Quarantine can restrict a version while the rest of the file record remains visible.

This layered model is important: DocuVault does not treat "can see file" as equivalent to "can do anything with file."

## Local Development

The quickest full-stack startup path is Docker Compose:

```bash
cp .env.example .env
docker compose up -d --wait
```

For live development with reloading:

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --wait
```

Primary local service URLs:

- Frontend: `http://localhost:5173`
- API: `http://localhost:8001`
- API docs: `http://localhost:8001/docs`
- MinIO console: `http://localhost:9011`
- Prometheus: `http://localhost:9091`
- Grafana: `http://localhost:3001`
- Keycloak: `http://localhost:8080`, when enabled

The frontend can also be worked on directly from `frontend` with:

```bash
npm run dev
npm run build
npm run preview
```

The backend test suite lives under `backend/tests`.

## Feature Map

| Area | What It Does | Primary UI |
| --- | --- | --- |
| Authentication | Register, login, refresh, logout, current user lookup | Login, Register |
| Files | Upload, download, preview, rename, move, delete, restore, permanently delete | My Files |
| Folders | Create, browse, breadcrumb, tree, move, trash, restore | My Files |
| Search | Query files, filter results, save searches | Search |
| Sharing | Grant and revoke user or group access | Share dialog, Permissions panel |
| Groups | Create groups and manage members | Admin Groups |
| Metadata | Define fields and assign file values | Admin Metadata, Metadata panel |
| Tags | Create tags and attach them to files | Tag editor |
| Versions | List, add, restore, and prune versions | Preview and lifecycle panels |
| Comments | Add and list file comments | Comments panel |
| Notifications | View and mark notifications read | Top bar |
| Governance | Retention categories and legal holds | Admin Governance |
| Disposition | Generate, approve, reject, complete, and certify disposal | Admin Disposition |
| Data Protection | Disable previews or downloads for selected files | Admin Data Protection, Data Protection panel |
| Security | Quarantine, release, or delete unsafe versions | Admin Security |
| Audit | Search audit entries and export CSV | Admin Audit |
| Storage | Review storage usage and manage quotas | Admin Storage |
| Reports | Usage, sharing, audit, retention, search, storage, and activity reports | Admin Reports |
| Import / Export | Create and monitor data movement jobs | Admin Import / Export |
| Backups | Create backups and restore jobs | Admin Backups |
| Sync | Register devices and retrieve changes | Admin Devices |
| Developer | Create and revoke API tokens | Developer |
| Webhooks | Configure event delivery and retry failed deliveries | Webhooks |
| System | Health checks and service status | Admin System Health |

## Current Implementation Notes

The repository contains frontend pages, backend APIs, database models, Alembic migrations, and backend tests for the feature areas above. Some features are infrastructure foundations for larger workflows, especially sync, import/export, backup, indexing, and policy automation. In those areas, the UI and APIs expose the core management surfaces while external clients or background workers complete the broader operational loop.

For exact request and response shapes, use the generated FastAPI docs at `http://localhost:8001/docs` when the backend is running.
