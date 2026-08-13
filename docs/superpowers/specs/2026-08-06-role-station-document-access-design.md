# Role- and Station-Based Document Access Design

## Purpose

DocuVault must grant selected business roles automatic access to uploaded documents without requiring per-resource sharing grants. System Administrators, Masters, and Deputy Masters need platform-wide document management. Assistant Masters need equivalent management within the estate-file stations assigned to them. Existing ownership, workspace membership, group access, explicit sharing, estate workflow rules, and security safeguards remain applicable.

## Approved Authorization Matrix

| Principal | Automatic scope | Automatic document actions | Excluded actions |
| --- | --- | --- | --- |
| System Administrator | Every workspace, folder, and uploaded document | View, preview, download, upload versions, rename, move, share, trash, restore, permanently delete | Ownership transfer unless separately authorized, new-file upload authority, security-policy bypass |
| Master | Every workspace, folder, and uploaded document | View, preview, download, upload versions, rename, move, share, trash, restore | Permanent deletion, ownership transfer unless separately authorized, new-file upload authority, security-policy bypass |
| Deputy Master | Every workspace, folder, and uploaded document | View, preview, download, upload versions, rename, move, share, trash, restore | Permanent deletion, ownership transfer unless separately authorized, new-file upload authority, security-policy bypass |
| Assistant Master | Estate folders and their descendants where `Region / Office` matches any assigned station | View, preview, download, upload versions, rename, move, share, trash, restore | Permanent deletion, ownership transfer unless separately authorized, new-file upload authority, out-of-station estate content, security-policy bypass |

An Assistant Master also retains any ordinary access obtained through resource ownership, workspace membership, group membership, or explicit sharing. If multiple roles or grants apply, the most permissive applicable decision wins.

These automatic document privileges do not change estate-business workflow authority. The global roles may view estate record metadata, including records whose station is missing, but editing estate metadata, assigning records, reviewing, returning, or verifying records continues to require the existing business permission and estate scope checks.

## Station Catalog and Normalization

The authoritative station catalog is:

- Mbabane (`mbabane`)
- Manzini (`manzini`)
- Nhlangano (`nhlangano`)
- Siteki (`siteki`)
- Lobamba (`lobamba`)
- Siphofaneni (`siphofaneni`)
- Simunye (`simunye`)
- Hlathikhulu (`hlathikhulu`)
- Pigg's Peak (`piggs_peak`)

The backend validates station assignments against this catalog. Matching normalizes capitalization, leading and trailing whitespace, internal spacing, apostrophes, and underscore separators before comparing canonical values. The estate record source of truth is `EstateFile.metadata_payload["file_identification"]["region_office"]`.

## Station Assignment Storage

The existing `user_access_scope` table stores station assignments. Each assignment uses:

- `user_id`: the assigned user;
- `scope_type`: `office`;
- `office_id`: the canonical station identifier;
- `region_id`: unchanged and unused by this feature;
- `assigned_file_id`: unchanged and unused by this feature.

A database migration will normalize existing office identifiers, remove exact duplicate user/office assignments, and add a uniqueness constraint on `(user_id, scope_type, office_id)`. Office-scope rows require a non-null, catalog-valid `office_id`. One Assistant Master may have any number of station rows.

No station is inferred for an existing Assistant Master. An authorized administrator must select assignments explicitly.

## Administration API and UI

The RBAC API will provide:

- an authenticated endpoint that returns the valid station catalog;
- an endpoint that returns a user's assigned stations as part of user/access administration data;
- an idempotent replace operation for a user's complete station assignment set.

Reading station assignments follows existing user-administration visibility. Replacing assignments requires `roles.assign`, which normally belongs to System Administrators. The replacement validates every identifier, writes the complete set transactionally, and audits the previous and resulting station lists.

The Users and Roles page will add a Station Assignments multi-select for the selected user. It uses the backend catalog, supports multiple selections, displays Pigg's Peak with its apostrophe, saves the complete set, and shows the assignments returned by the server. Assignments may be stored for a user without the Assistant Master role, but they become effective only while that role is effective.

## Central Authorization Policy

The existing permission service remains the single entry point for generic resource authorization. It will preserve current ownership, workspace membership, group membership, explicit-resource grants, and inheritance, then add role- and station-derived decisions.

Authorization decisions must be action-aware. A broad numeric permission rank must not silently grant actions outside the approved matrix. The policy will expose or support checks for:

- resource discovery and traversal;
- view, preview, and download;
- file-version upload;
- rename and move;
- sharing and permission management;
- soft deletion and restoration;
- permanent deletion;
- ownership transfer;
- new-file upload.

The role overlay is mandatory behavior for the named system roles and uses effective role slugs, including the legacy `admin` to `system_administrator` compatibility mapping. Custom business permission-key changes continue to govern estate workflows but do not remove these mandatory document-scope rules.

### Global Roles

System Administrator, Master, and Deputy Master can discover all non-deleted workspaces and all files and folders required to browse them. Their approved automatic actions apply to files regardless of uploader, workspace membership, explicit grants, or estate association.

Master and Deputy Master cannot permanently delete. System Administrator is the only role receiving automatic permanent-delete authority. Existing explicit ownership or resource permissions cannot bypass this restriction for users outside the System Administrator role. Permanent deletion remains subject to legal holds and other existing deletion safeguards.

### Assistant Master Station Scope

For a file or folder, the policy walks folder ancestry to find an `EstateFile.folder_id` root. The estate record's normalized `Region / Office` is compared with the user's normalized station assignments. A match grants the approved Assistant Master document actions to the estate root and all descendants.

An estate record with a missing or invalid station grants no automatic Assistant Master station access. Existing creator and individual-assignment rules remain active so Data Capture Officers, Records Clerks, and other authorized operational users can correct the anomaly. Master, Deputy Master, and System Administrator retain their global access.

An Assistant Master may also receive individual estate-record workflow access through existing assignment rules. That individual workflow assignment is distinct from automatic document management unless ordinary resource permissions or station scope also authorize the underlying documents.

### Safe Ancestor Traversal

An Assistant Master must be able to navigate from a workspace root to a matching estate folder without seeing neighboring stations. A folder that is an ancestor of at least one accessible estate root receives traversal-only visibility:

- the user may open it to continue navigation;
- each child is filtered independently;
- inaccessible sibling estate folders and files are omitted;
- traversal-only access does not allow rename, move, share, upload, delete, or inheritance to unrelated descendants.

This prevents workspace-level visibility from accidentally becoming inherited access to every folder in that workspace.

## Endpoint and Surface Coverage

The policy must be enforced consistently across:

- workspace listing and workspace-root contents;
- folder details, contents, tree, and breadcrumbs;
- file info, download, preview, and preview content;
- file version listing and upload;
- rename and move operations;
- sharing and resource-permission operations;
- starred files, barcode lookup, and Shared with Me;
- normal search and indexed search results;
- trash listing, soft deletion, restoration, and permanent deletion;
- estate-record listing and direct lookup for global roles, station-matched Assistant Masters, and users covered by existing creator or individual-assignment rules.

Global-role users see all applicable resources in Files, Search, barcode lookup, and Trash. Assistant Masters see station-matched resources plus ordinarily authorized resources. Shared with Me remains a view of explicit shares rather than a duplicate list of automatic role access.

File and folder permanent-delete endpoints require an effective System Administrator role in addition to all existing resource-state, legal-hold, and integrity checks. Ownership-transfer endpoints ignore automatic role/station management and continue to require existing ownership or explicit manager authority.

New-file upload endpoints continue to require existing contributor access and, for estate scanning workflows, the relevant business permission. Automatic global-role or Assistant Master station management alone does not authorize new uploads.

## Error Handling and Security Boundaries

An inaccessible resource continues to use not-found responses where the existing API avoids disclosing resource existence. A visible resource with a prohibited action returns a forbidden response with a clear permission message.

Automatic access never bypasses:

- malware quarantine or unsafe-file restrictions;
- data-protection preview or download restrictions;
- legal holds;
- retention and lifecycle integrity rules;
- estate workflow separation-of-duties rules.

Station assignment changes, privileged management actions already covered by audit logging, and permanent deletion are auditable. Audit metadata for station changes includes target user, previous stations, resulting stations, and acting user.

## Migration and Rollout

The rollout sequence is:

1. Apply the station-scope normalization and uniqueness migration.
2. Deploy the backend station catalog, assignment APIs, and centralized policy changes.
3. Deploy the Users and Roles station multi-select and access-aware browser behavior.
4. Verify legacy admin compatibility and existing Master/Deputy Master assignments.
5. Have a System Administrator assign one or more stations to each Assistant Master.
6. Run application health checks and permission smoke tests against the running deployment.

No existing explicit resource permission is deleted or rewritten. Role or station removal takes effect on the next authorization check without a background grant-reconciliation process.

## Testing Strategy

Backend policy and API tests will cover:

- platform-wide discovery and every approved action for System Administrator, Master, and Deputy Master;
- System Administrator-only file and folder permanent deletion;
- denial of ownership transfer and new-file upload when access comes only from automatic role/station scope;
- one and multiple Assistant Master station assignments;
- station normalization, including `Pigg's Peak` and `piggs_peak`;
- matching and non-matching estate folders, nested descendants, and moved documents;
- blank or invalid station behavior and the creator/operational correction exception;
- multi-role precedence and ordinary explicit sharing outside assigned stations;
- workspace and ancestor traversal without sibling-station leakage;
- Search, barcode, starred, Trash, preview, download, versions, sharing, move, soft delete, and restore;
- direct API calls that bypass frontend navigation;
- preservation of malware, data-protection, legal-hold, retention, and estate workflow controls.

Frontend tests will cover station catalog loading, multi-selection, replacement, error feedback, and Pigg's Peak display. Existing file-browser behavior will be regression-tested for global roles, station traversal, filtered contents, and action availability.

Verification includes the targeted backend tests, the full relevant authorization regression suite, frontend unit tests, a production frontend build, database migration execution, and post-deployment application health checks.

## Success Criteria

The feature is complete when:

1. System Administrator, Master, and Deputy Master can find and perform the approved actions on every uploaded document, including generic uploads owned by other users.
2. Only System Administrator can permanently delete files or folders.
3. An Assistant Master can manage documents in every assigned station and cannot discover content belonging only to an unassigned station.
4. Multiple station assignments and Pigg's Peak work consistently across API and UI.
5. Explicit shares continue to grant Assistant Masters access outside assigned stations.
6. Missing station metadata does not grant Assistant Master access but remains correctable by otherwise authorized creators or assignees.
7. No automatic role access grants ownership transfer, new-file upload authority, estate-workflow authority, or a bypass of existing security safeguards.
