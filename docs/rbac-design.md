# Estate Digitisation RBAC Design

## Purpose

This RBAC layer controls digitisation work for Master of the High Court estate files. It does not automate estate administration decisions. It protects capture, review, verification, reporting, physical file tracking, user administration, role administration, settings, and audit access.

The existing DocuVault ownership, workspace membership, group, explicit-grant, and inheritance permissions remain in place. Estate digitisation uses a separate business RBAC layer, while an action-aware document policy grants approved management of existing uploaded documents by global role or assigned station. A technical System Administrator can read estate metadata and manage uploaded documents globally, but does not receive estate-workflow mutation authority unless another effective business role grants it.

## Roles

| Role | Scope | Primary Responsibilities |
| --- | --- | --- |
| Master | All estate records | Oversight, management comments, management reports, audit visibility |
| Deputy Master | All operational records | Operational review, queue visibility, file assignment, reports |
| Assistant Master | Assigned records and Region / Office stations | Higher-level review, correction returns, assigned reports, and management of existing uploaded documents within assigned stations |
| Records Clerk | Assigned or created records | Initial file registration, registry metadata, physical file movement |
| Estate Examiner | Assigned records | Completeness review, examination remarks, correction returns |
| System Administrator | Technical administration and global documents | Users, roles, settings, logs, lookup/system configuration, existing uploaded-document management, permanent deletion, and read-only estate metadata |
| Data Capture Officer | Assigned or created records | Draft capture, corrections, scan uploads, submit for quality check |

Users may have more than one role. When explicit RBAC roles are not assigned, legacy users keep compatibility mappings: `admin` maps to System Administrator, `editor` maps to Data Capture Officer, and `viewer` has no estate business role.

## Permission Matrix

| Action | Master | Deputy Master | Assistant Master | Records Clerk | Estate Examiner | System Administrator | Data Capture Officer |
| --- | --- | --- | --- | --- | --- | --- | --- |
| View estate metadata | All | All | Assigned/station | Assigned/created | Assigned | All, read only | Assigned/created |
| Create file | None | None | None | Create | Create initial/draft | None | Create |
| Edit draft file | None | None | Returned only | Registry fields | None | None | Own assigned draft |
| Edit submitted file | None | None | None | Registry fields | None | None | None |
| Submit for quality check | None | None | None | None | None | None | Own assigned |
| Review file | Read only | Review | Review | None | Review | None | None |
| Return for correction | None | Yes | Yes | None | Yes | None | None |
| Verify file | None | None | Yes | None | Yes | None | None |
| Assign file | None | Yes | None | None | None | None | None |
| Upload scanned document | Read only | Read only | Read only | Assigned | Read only | None | Assigned |
| Replace scanned document | None | None | None | None | None | None | Assigned before verification |
| Download scanned document | All | All | Assigned/station | Assigned | Assigned | All | Assigned |
| Delete scanned document | None | None | None | None | None | None | None |
| View reports | Management | Operational | Assigned/region | Physical tracking | Assigned quality/exception | System only | None |
| Export reports | Management | Operational | None | None | None | Access-control only | None |
| Manage physical file movement | None | None | None | Yes | None | None | None |
| Manage users | None | None | None | None | None | Admin | None |
| Manage roles | None | None | None | None | None | Admin | None |
| View audit logs | Estate actions | Operational areas | None | None | None | Login/access/system logs | None |
| Manage system settings | None | None | None | None | None | Admin | None |

## Permission Keys

Estate content permissions use structured keys such as `file.view`, `file.create`, `file.edit.draft`, `file.edit.returned`, `file.submit_quality_check`, `file.review`, `file.return_correction`, `file.verify`, `file.assign`, `scans.upload`, `scans.replace`, `scans.download`, `reports.view`, `reports.export`, `reports.management`, `physical_file.update_movement`, `users.create`, `users.deactivate`, `roles.assign`, `roles.manage`, `audit.view`, and `settings.manage`.

## Workflow Rules

1. Data Capture Officers may edit only draft or returned records they created or were assigned.
2. Submitted records are read-only to Data Capture Officers unless returned for correction.
3. Estate Examiners and Assistant Masters may review assigned records and return them for correction.
4. Records Clerks may update physical movement metadata at any time, with audit logging.
5. The user who captured a file cannot verify that same file.
6. Verified files are read-only except for authorized review/comment and registry movement actions.
7. System Administrators can read estate metadata and manage existing uploaded documents, but cannot edit or verify estate workflow content unless separately assigned a business role.
8. Role assignments, role removals, permission changes, estate workflow transitions, report exports, and physical movement updates are audited.

## Uploaded-Document Role and Station Policy

The uploaded-document policy is separate from estate workflow permissions:

- System Administrator, Master, and Deputy Master can discover, traverse, view, preview, download, upload a new version, rename, move, share, trash, and restore every existing uploaded document.
- Only System Administrator can permanently delete files or folders. Ownership and explicit `owner` grants do not cross this boundary. Legal holds, quarantine, lifecycle, retention, and data-protection controls still apply.
- Assistant Master receives the same approved management actions only for estate roots whose `file_identification.region_office` matches one of the user's station assignments, and for their descendants. The role receives traversal-only access to necessary ancestors.
- The authoritative stations are Mbabane, Manzini, Nhlangano, Siteki, Lobamba, Siphofaneni, Simunye, Hlathikhulu, and Pigg's Peak. A user can hold multiple assignments.
- Blank or invalid station metadata grants no automatic Assistant Master access. The creator and users with ordinary individual or group access retain access so the record can be corrected.
- Explicit ownership, membership, group, and direct sharing continue to work outside automatic station scope. `Shared with Me` remains limited to explicit grants.
- Automatic role or station access never grants new-file upload, ownership transfer, estate-workflow mutation, version restore, barcode/tag/metadata mutation, or policy bypasses. Automatically authorized sharing cannot be used to mint contributor-or-higher permissions.

System Administrators assign stations in **Admin > Users**. Select an active user, use **Station Assignments** to choose one or more offices, and select **Save Station Assignments**. Assignments are stored independently but become effective for automatic station document access only while Assistant Master is an effective role. Removing an assignment revokes its automatic access on the next request.

## Backend Enforcement

The backend is the final authority. The frontend may hide menus and disable buttons, but every protected endpoint checks RBAC before changing or exposing data.

The implementation adds:

- `roles`, `permissions`, `role_permissions`, `user_roles`, and `user_access_scope` tables.
- Seed data for the seven default roles and the default permission set.
- RBAC service helpers for effective roles, effective permissions, estate record scope checks, and audit logging.
- API routes for listing roles/permissions, assigning/removing roles, updating role permissions, checking permission keys, and exporting an access-control report.
- Estate-file workflow endpoints for submit, review, return, verify, assign, and physical movement updates.

## Frontend Enforcement

The authenticated profile includes role names and permission keys. Navigation and action buttons use these keys to hide or disable restricted actions. Unauthorized users see clear permission messages, while backend checks still block direct API manipulation.
