# QA Defects Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix the four live QA defects in indexing/search, authentication feedback, keyboard accessibility, and mobile navigation, with automated regression coverage.

**Architecture:** Keep the current FastAPI/Celery/OpenSearch and React/Vite structure. Correct the boto3 response contract at the search-index boundary, make 401 redirect behavior opt-out for credential requests, add a small shared accessible-dialog primitive, turn the mobile sidebar into a controlled drawer, and add Vitest/Testing Library coverage beside the frontend source.

**Tech Stack:** Python 3.11, FastAPI, Celery, boto3, OpenSearch, pytest, React 18, TypeScript, Vite, Vitest, React Testing Library.

## Global Constraints

- Preserve all existing HTTP API request and response contracts.
- Preserve protected-route 401 cleanup and redirect behavior.
- Preserve desktop navigation and existing mouse interactions.
- Use test-first red-green-refactor cycles for every behavior change.
- Do not change unrelated user data, migrations, or deployment ports.

---

### Task 1: Read boto3 object bodies correctly during indexing

**Files:**
- Modify: `backend/app/services/search_index.py`
- Modify: `backend/tests/test_search.py`

**Interfaces:**
- Consumes: `storage_client.get_object(Bucket: str, Key: str) -> dict` from boto3.
- Produces: `_extract_text_content(...) -> str`, reading and closing `response["Body"]`.

- [ ] Add a failing test whose storage client returns `{"Body": body}` and asserts decoded content plus `body.close()`.
- [ ] Run `docker compose run --rm --build api pytest tests/test_search.py::test_index_document_reads_boto3_body -q`; expect failure because the dictionary has no `read` method.
- [ ] Change `_extract_text_content` to obtain `body = response["Body"]`, read it in `try`, and close it in `finally`.
- [ ] Add a non-text test proving storage is not fetched and a decode test proving invalid UTF-8 is replaced rather than crashing.
- [ ] Run `docker compose run --rm --build api pytest tests/test_search.py -q`; expect all search tests to pass.

### Task 2: Keep the login page in control of credential failures

**Files:**
- Modify: `frontend/package.json`
- Modify: `frontend/package-lock.json`
- Modify: `frontend/src/api/client.ts`
- Modify: `frontend/src/pages/Login.tsx`
- Create: `frontend/src/test/setup.ts`
- Create: `frontend/src/api/client.test.ts`
- Create: `frontend/src/pages/Login.test.tsx`
- Modify: `frontend/vite.config.ts`

**Interfaces:**
- Produces: an Axios request config flag `skipAuthRedirect?: boolean` used by login/register requests.
- Produces: login UI text `Incorrect email or password` in a `role="alert"` element.

- [ ] Add Vitest, jsdom, Testing Library, and user-event dependencies plus a `test` script.
- [ ] Add a failing interceptor test proving a login 401 does not clear tokens or assign `/login`, while a protected API 401 still does.
- [ ] Run `npm.cmd test -- src/api/client.test.ts`; expect the login-401 assertion to fail.
- [ ] Extend Axios request config typing with `skipAuthRedirect` and set it on login/register; redirect only when the flag is absent.
- [ ] Add a failing Login component test for friendly alert copy and a disabled submit button while pending.
- [ ] Run `npm.cmd test -- src/pages/Login.test.tsx`; expect the alert/disabled assertions to fail.
- [ ] Add pending state, friendly Axios 401 mapping, `role="alert"`, and duplicate-submit prevention.
- [ ] Run `npm.cmd test`; expect all frontend tests to pass.

### Task 3: Make context menus keyboard-operable

**Files:**
- Modify: `frontend/src/components/ContextMenu.tsx`
- Create: `frontend/src/components/ContextMenu.test.tsx`

**Interfaces:**
- Produces: `role="menu"` container and `role="menuitem"` buttons with roving focus.

- [ ] Add failing tests for initial focus, ArrowUp/ArrowDown, Home/End, Enter, disabled items, Escape, and focus restoration.
- [ ] Run `npm.cmd test -- src/components/ContextMenu.test.tsx`; expect semantic-role and keyboard failures.
- [ ] Render menu items as semantic buttons, focus the first enabled item, implement roving keyboard focus, and return focus to the previously active element on close.
- [ ] Run the focused test file and then `npm.cmd test`; expect all tests to pass.

### Task 4: Give modal workflows shared dialog semantics

**Files:**
- Create: `frontend/src/components/DialogShell.tsx`
- Create: `frontend/src/components/DialogShell.test.tsx`
- Modify: `frontend/src/components/NewFolderModal.tsx`
- Modify: `frontend/src/components/AdvancedSearchDialog.tsx`
- Modify: `frontend/src/components/MoveDialog.tsx`
- Modify: `frontend/src/components/OwnershipTransferDialog.tsx`
- Modify: `frontend/src/components/ShareDialog.tsx`
- Modify: `frontend/src/components/UploadRequestDialog.tsx`
- Modify: `frontend/src/pages/Files.tsx`

**Interfaces:**
- Produces: `DialogShell({ title, onClose, children, className? })` with `role="dialog"`, `aria-modal`, labelled title, focus trap, Escape close, backdrop close, and focus restoration.

- [ ] Add failing tests for dialog naming, initial focus, Tab/Shift+Tab trapping, Escape, backdrop close, and focus restoration.
- [ ] Run `npm.cmd test -- src/components/DialogShell.test.tsx`; expect failures because the component does not exist.
- [ ] Implement `DialogShell` and migrate each listed overlay without changing its form behavior or visible copy.
- [ ] Run `npm.cmd test` and `npm.cmd run build`; expect both to pass.

### Task 5: Replace the mobile navigation strip with a drawer

**Files:**
- Modify: `frontend/src/components/Layout.tsx`
- Modify: `frontend/src/styles.css`
- Create: `frontend/src/components/Layout.test.tsx`

**Interfaces:**
- Produces: a `Menu` button with `aria-expanded` and `aria-controls="primary-navigation"`; the same links remain in desktop and drawer navigation.

- [ ] Add failing tests proving the mobile menu starts closed, opens from the Menu button, closes on Escape/link activation/backdrop, and leaves desktop navigation visible.
- [ ] Run `npm.cmd test -- src/components/Layout.test.tsx`; expect mobile menu assertions to fail.
- [ ] Add controlled drawer state and responsive classes; remove the 210px wrapped mobile sidebar layout.
- [ ] Ensure drawer open/close manages focus and body overflow without changing desktop navigation.
- [ ] Run the focused test, full frontend tests, and production build.
- [ ] Browser-check 320x568, 390x844, 768x1024, and 1440x900 for horizontal overflow, overlap, and access to logout/admin links.

### Task 6: Run full regression and live indexing verification

**Files:**
- Modify: `docs/prd-acceptance-checklist.md`

**Interfaces:**
- Consumes all preceding fixes; produces current verification evidence only.

- [ ] Run `docker compose run --rm --build api pytest -q`; expect the full backend suite to pass.
- [ ] Run `npm.cmd test` and `npm.cmd run build`; expect both to pass without test failures.
- [ ] Run `docker compose up -d --wait`, upload a uniquely named text file, and wait for the Celery index task to complete.
- [ ] Search by filename and body text, verify both return the file, and verify `docker compose logs celery` has no indexing traceback.
- [ ] Repeat valid login, invalid login, protected-route expiry, keyboard context menu, dialog focus, and mobile drawer browser checks.
- [ ] Update the acceptance checklist with exact commands and results, then run `docker compose down` and remove temporary application data.

