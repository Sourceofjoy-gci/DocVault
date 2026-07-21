# Permanent User Deletion Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a true permanent-delete option for inactive users while blocking deletion of users that still own institutional content.

**Architecture:** Preserve the current soft-delete/deactivation endpoint and add a new hard-delete endpoint at `/api/v1/users/{user_id}/permanent`. The backend enforces permission, self-delete protection, inactive-only deletion, institutional record blockers, account-scoped cleanup, and audit anonymization; the frontend exposes a separate destructive action only for inactive users with `users.delete`.

**Tech Stack:** FastAPI, SQLAlchemy async ORM, pytest/httpx, React 18, TypeScript, Vite.

---

### Task 1: Backend API Contract

**Files:**
- Modify: `backend/tests/test_auth.py`
- Modify: `backend/app/services/rbac.py`
- Modify: `backend/app/api/v1/users.py`

- [ ] **Step 1: Write failing tests**

Add tests to `backend/tests/test_auth.py` for permanent deletion success and blockers. Use existing `make_system_administrator` and `login_headers` helpers, then assert the target user row is removed or the API returns the expected status.

- [ ] **Step 2: Run tests to verify RED**

Run: `python -m pytest backend/tests/test_auth.py -k "permanently_delete or permanent_delete" -v`

Expected: failures because `/api/v1/users/{user_id}/permanent` does not exist.

- [ ] **Step 3: Add RBAC permission**

Add `users.delete` to `DEFAULT_PERMISSIONS` in `backend/app/services/rbac.py` with module `users`, and rely on the existing `system_administrator: ALL_APPLICATION_PERMISSION_KEYS` mapping.

- [ ] **Step 4: Add hard-delete endpoint**

In `backend/app/api/v1/users.py`, add `@router.delete("/{user_id}/permanent", status_code=204)`. The endpoint must require `users.delete`, reject self-delete with `400`, return `404` for missing users, return `409` for active users, return `409` when protected owned content exists, clean account-scoped rows, anonymize audit entries, delete the user row, and commit.

- [ ] **Step 5: Run backend tests to verify GREEN**

Run: `python -m pytest backend/tests/test_auth.py -k "permanently_delete or permanent_delete" -v`

Expected: all selected permanent-delete tests pass.

### Task 2: Frontend Admin Action

**Files:**
- Modify: `frontend/src/api/client.ts`
- Modify: `frontend/src/pages/AdminUsers.tsx`

- [ ] **Step 1: Add API client method**

Add `permanentDelete: (id: string) => api.delete(\`/api/v1/users/${id}/permanent\`)` to `usersApi`.

- [ ] **Step 2: Add UI permission and action state**

In `AdminUsers.tsx`, derive `canDeleteUsers = hasPermission('users.delete')`. Add state for the permanent delete confirmation and pending request.

- [ ] **Step 3: Rename soft-delete copy**

Keep the current soft delete behavior but change button and toast text from delete wording to deactivate wording.

- [ ] **Step 4: Add permanent delete control**

Show the permanent delete confirmation only when `selectedUser.is_active` is false, `canDeleteUsers` is true, and the selected user is not the current user. On success, clear the confirmation, reload users, and show a success toast. On `409`, show the API detail message.

- [ ] **Step 5: Run frontend build**

Run: `npm run build` from `frontend`.

Expected: TypeScript and Vite build exit with code 0.

### Task 3: Verification

**Files:**
- Verify: `backend/tests/test_auth.py`
- Verify: `frontend/src/pages/AdminUsers.tsx`
- Verify: `frontend/src/api/client.ts`

- [ ] **Step 1: Run targeted backend tests**

Run: `python -m pytest backend/tests/test_auth.py -v`

Expected: auth and user-management tests pass.

- [ ] **Step 2: Run frontend build**

Run: `npm run build` from `frontend`.

Expected: build exits with code 0.

- [ ] **Step 3: Review changed files**

Run: `git diff -- backend/app/api/v1/users.py backend/app/services/rbac.py backend/tests/test_auth.py frontend/src/api/client.ts frontend/src/pages/AdminUsers.tsx docs/superpowers/specs/2026-06-25-permanent-user-deletion-design.md docs/superpowers/plans/2026-06-25-permanent-user-deletion.md`

Expected: diff only contains the permanent user deletion feature and documentation.
