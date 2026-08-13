# Task 3 Report: Action-Aware Document Policy Core

## Delivered behavior

- Added `document_access.py` with the documented action and automatic-scope types, `AccessDecision`, automatic scope resolution, action checks, and 404/403 enforcement.
- Global document roles receive management actions everywhere; permanent deletion is exclusive to an effective System Administrator.
- Assistant Masters receive automatic station scope only when estate-root ancestry has matching normalized `metadata["file_identification"]["region_office"]`; strict ancestors receive traversal-only scope, with cycle-safe traversal.
- Ownership transfer and new-file upload remain ordinary-permission-only actions.
- The legacy `admin` role now always adds `system_administrator` to effective roles while editor/viewer fallback behavior remains unchanged when explicit business roles exist.

## Red / green evidence

- RED: `docker exec docuvault-role-station-test-runner pytest -q tests/test_document_role_access.py` initially failed with the expected missing-interface error: `AttributeError: module 'app.services.permissions' has no attribute 'can_perform_action'`. The same red run also exposed the missing legacy-admin overlay assertion.
- GREEN: the final targeted run completed with `9 passed, 1 warning in 2.32s`.

## Test results

- `pytest -q tests/test_document_role_access.py`: 9 passed.
- `pytest -q tests/test_business_rbac.py`: 16 passed.
- The combined `tests/test_permissions.py tests/test_business_rbac.py` runner bridge twice returned after progress output without a pytest summary or exit result. The controller will run independent regressions. The two shared-folder permission tests that were not represented by the bridge's final output each passed when run individually.

## Commit

- `918f62d feat: add role and station document policy`

## Concerns

- This task provides the policy core and public permission-service entry points. Endpoint adoption and resource-list filtering are intentionally left to later tasks.

## Fix round 1

### Changed files

- `backend/app/services/document_access.py`
- `backend/tests/test_document_role_access.py`
- `.superpowers/sdd/2026-08-06-role-station-document-access/task-3-report.md`

### RED evidence

Command:

```bash
docker exec docuvault-role-station-test-runner sh -lc 'cd /repo/backend && pytest -q tests/test_document_role_access.py'
```

Output:

```text
FAILED tests/test_document_role_access.py::test_file_in_estate_container_does_not_inherit_folder_traversal_scope
  AssertionError: assert 'traversal' is None
FAILED tests/test_document_role_access.py::test_require_action_hides_traversal_only_folder_for_non_traverse_actions[view]
  AssertionError: assert 403 == 404
FAILED tests/test_document_role_access.py::test_require_action_hides_traversal_only_folder_for_non_traverse_actions[share]
  AssertionError: assert 403 == 404
3 failed, 9 passed, 1 warning in 2.93s
```

### GREEN evidence

Focused command:

```bash
docker exec docuvault-role-station-test-runner sh -lc 'cd /repo/backend && pytest -q tests/test_document_role_access.py'
```

Output:

```text
12 passed, 1 warning in 2.83s
```

Relevant RBAC regression command:

```bash
docker exec docuvault-role-station-test-runner sh -lc 'cd /repo/backend && pytest -q tests/test_business_rbac.py'
```

Output:

```text
16 passed, 4 warnings in 20.98s
```

### Self-review

- File resources resolve only a station-root ancestry match; the strict-ancestor traversal branch is disabled for files, so files stored in an estate container remain hidden.
- `require_action()` now determines visibility from the actual `view` decision. Traversal-only folders are therefore `404` for `view`, `share`, and other non-traverse denials, while ordinary or automatic view access remains eligible for `403` when a higher action is denied.
- The added tests exercise the real policy and HTTP result without mocks. No unrelated production files changed.
