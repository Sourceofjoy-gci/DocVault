# Permanent User Deletion Design

## Context

Administrators currently use the user-management delete action to deactivate users. Deactivated users remain in the database with `is_active = false`, so they still appear as inactive accounts in the admin user list.

## Decision

Keep deactivation as the reversible account-disabling action and add a separate permanent deletion action for inactive users. Permanent deletion removes the user account and account-scoped records from the database, but it does not delete institutional content. If a user still owns or authored content that should remain part of the institution's record, the API blocks the hard delete and reports that those records must be reassigned or deleted first.

## Backend

Add `DELETE /api/v1/users/{user_id}/permanent`.

The endpoint requires a dedicated `users.delete` permission. `system_administrator` receives this permission through the existing RBAC defaults. The endpoint must reject deleting the current authenticated user.

The endpoint only allows permanent deletion of an inactive user. Active users must be deactivated first through the existing `DELETE /api/v1/users/{user_id}` endpoint.

Before deleting the user row, the endpoint checks for owned institutional content:

- Workspaces where the user is owner.
- Folders created by the user.
- Files uploaded by the user.
- File versions created by the user.
- Estate files created by the user.
- Groups created by the user.
- Legal holds placed by the user.

If any of those records exist, the API returns `409 Conflict`. This keeps document and estate records from being silently removed.

When deletion is allowed, the endpoint removes or detaches account-scoped records that only exist because the account exists, including role assignments, access scopes, tokens, saved searches, memberships, personal grants, devices, notifications, sync events, webhooks, upload sessions, upload requests, and comments. Audit entries are anonymized by setting `user_id` to `NULL` instead of deleting the audit log.

## Frontend

In `AdminUsers.tsx`, keep the current delete control for active users but label it as deactivation. Add a separate permanent delete control for inactive users when the admin has `users.delete`, the selected user is not the current user, and a user is selected. The permanent delete flow uses a confirmation prompt and displays the API conflict message when deletion is blocked by owned content.

## Testing

Add backend tests proving:

- A system administrator can permanently delete an inactive user with no owned institutional content.
- Permanent deletion is blocked while the user is active.
- Permanent deletion is blocked when the user owns institutional content.
- A system administrator cannot permanently delete their own account.

Run the targeted backend tests and the frontend TypeScript build.
