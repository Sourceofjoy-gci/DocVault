# Role- and Station-Based Document Access Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Grant System Administrator, Master, and Deputy Master platform-wide uploaded-document management, grant Assistant Masters equivalent management within assigned `Region / Office` stations, and reserve permanent deletion for System Administrators.

**Architecture:** Keep ordinary resource ownership, membership, group, explicit-grant, and inheritance logic intact. Add a station domain service and an action-aware document-policy overlay that derives global, station, or traversal-only scope at request time; API endpoints opt into named actions so automatic management cannot accidentally grant ownership transfer or new-file upload. Reuse `user_access_scope` for multi-station assignments and expose them through the existing RBAC and Users and Roles surfaces.

**Tech Stack:** Python 3.11, FastAPI, SQLAlchemy async ORM, Alembic, PostgreSQL 16, pytest/HTTPX, React 18, TypeScript 5.6, TanStack Query, Vitest, Testing Library, Docker Compose.

## Global Constraints

- The authoritative station catalog is Mbabane, Manzini, Nhlangano, Siteki, Lobamba, Siphofaneni, Simunye, Hlathikhulu, and Pigg's Peak.
- `EstateFile.metadata_payload["file_identification"]["region_office"]` is the station source of truth.
- System Administrator, Master, and Deputy Master can view, preview, download, upload versions, rename, move, share, trash, and restore every uploaded document.
- Only System Administrator can permanently delete files or folders, even when another user owns the resource or has an explicit owner grant.
- Assistant Master receives the approved management actions only for station-matched estate roots and descendants, plus ordinary explicit/ownership access elsewhere.
- Automatic role or station access does not grant ownership transfer, new-file upload authority, estate-workflow authority, malware/data-protection/legal-hold bypasses, or access to an unassigned station.
- Missing or invalid station metadata grants no automatic Assistant Master access; existing creator and individual-assignment access remains available for correction.
- Preserve unrelated working-tree changes in `backend/app/main.py`, Docker/nginx files, `deploy/`, `hardening/`, and production-readiness documentation.

---

## File Structure

- Create `backend/app/services/stations.py`: authoritative station catalog, normalization, reads, and transactional station replacement.
- Create `backend/app/services/document_access.py`: role/station scope derivation and action allowlists; no HTTP response construction.
- Modify `backend/app/services/permissions.py`: combine ordinary permission levels with named document actions and expose `can_perform_action` and `require_action`.
- Modify `backend/app/services/rbac.py`: let global roles view all estate records and let Assistant Masters view station-matched records without broadening workflow actions.
- Create `backend/alembic/versions/029_add_station_scope_constraints.py`: normalize office rows and enforce valid, unique assignments.
- Modify `backend/app/models/rbac.py` and `backend/tests/conftest.py`: mirror station-scope constraints in production and test metadata.
- Modify `backend/app/api/v1/rbac.py` and `backend/app/api/v1/users.py`: station catalog and replacement APIs plus station data in user responses.
- Modify `backend/app/api/v1/workspaces.py`, `folders.py`, `files.py`, `permissions.py`, and `estate_files.py`: named-action enforcement and filtered discovery; existing search endpoints inherit the centralized file filter.
- Modify `frontend/src/constants/estateOffices.ts`, `frontend/src/types/index.ts`, `frontend/src/api/client.ts`, and `frontend/src/pages/AdminUsers.tsx`: Pigg's Peak and multi-station administration.
- Create `frontend/src/pages/AdminUsers.test.tsx`: station administration UI tests.
- Modify `docs/rbac-design.md`, `docs/application-guide.md`, and `docs/docuvault-user-technical-manual.md`: operator and user documentation.

---

### Task 1: Station Catalog, Storage Rules, and Migration

**Files:**
- Create: `backend/app/services/stations.py`
- Create: `backend/alembic/versions/029_add_station_scope_constraints.py`
- Modify: `backend/app/models/rbac.py:78-87`
- Modify: `backend/tests/conftest.py:518-524`
- Modify: `backend/tests/test_business_rbac.py`

**Interfaces:**
- Produces: `StationDefinition(slug: str, label: str)`.
- Produces: `STATIONS: tuple[StationDefinition, ...]` and `STATION_IDS: frozenset[str]`.
- Produces: `normalize_station_id(value: str | None) -> str | None`; returns a canonical catalog slug or `None` for blank/unknown input.
- Produces: `assigned_station_ids(db: AsyncSession, user_id: UUID) -> set[str]`.
- Produces: `replace_station_assignments(db: AsyncSession, user_id: UUID, station_ids: Iterable[str]) -> tuple[set[str], set[str]]`; returns `(previous, current)` without committing.
- Produces: `estate_station_id(estate_file) -> str | None` and `estate_matches_user_stations(db: AsyncSession, user_id: UUID, estate_file) -> bool`.

- [ ] **Step 1: Write failing catalog and persistence tests**

Add tests with exact canonical expectations and database replacement behavior:

```python
def test_station_catalog_normalizes_display_variants():
    assert stations.normalize_station_id(" Pigg’s Peak ") == "piggs_peak"
    assert stations.normalize_station_id("PIGG'S_PEAK") == "piggs_peak"
    assert stations.normalize_station_id("Nhlangano") == "nhlangano"
    assert stations.normalize_station_id("") is None
    assert stations.normalize_station_id("unknown office") is None

@pytest.mark.asyncio
async def test_replace_station_assignments_is_multi_value_and_idempotent(db_session):
    user = models.User(
        email="station-target@test.com",
        password_hash="not-used",
        display_name="Station Target",
        role="viewer",
    )
    db_session.add(user)
    await db_session.flush()
    previous, current = await stations.replace_station_assignments(
        db_session, user.id, ["mbabane", "piggs_peak", "mbabane"]
    )
    assert previous == set()
    assert current == {"mbabane", "piggs_peak"}
    assert await stations.assigned_station_ids(db_session, user.id) == current
    previous, current = await stations.replace_station_assignments(
        db_session, user.id, ["piggs_peak"]
    )
    assert previous == {"mbabane", "piggs_peak"}
    assert current == {"piggs_peak"}
```

- [ ] **Step 2: Run the tests and verify the missing module failure**

Run: `docker compose run --rm api pytest tests/test_business_rbac.py -k 'station_catalog or replace_station' -v`

Expected: FAIL because `app.services.stations` and its interfaces do not exist.

- [ ] **Step 3: Implement the station service and ORM constraint**

Use an immutable catalog and normalize punctuation before lookup:

```python
@dataclass(frozen=True)
class StationDefinition:
    slug: str
    label: str

STATIONS = (
    StationDefinition("mbabane", "Mbabane"),
    StationDefinition("manzini", "Manzini"),
    StationDefinition("nhlangano", "Nhlangano"),
    StationDefinition("siteki", "Siteki"),
    StationDefinition("lobamba", "Lobamba"),
    StationDefinition("siphofaneni", "Siphofaneni"),
    StationDefinition("simunye", "Simunye"),
    StationDefinition("hlathikhulu", "Hlathikhulu"),
    StationDefinition("piggs_peak", "Pigg's Peak"),
)
```

Normalize Unicode apostrophes to ASCII, remove apostrophes, collapse non-alphanumeric runs to `_`, and accept only `STATION_IDS`. In `replace_station_assignments`, reject any supplied value that does not normalize to a catalog entry, delete only `scope_type == "office"` rows for the target user, add the sorted canonical set, and `flush()` without committing.

Add this model constraint in both production and test models:

```python
__table_args__ = (
    UniqueConstraint("user_id", "scope_type", "office_id", name="uq_user_access_scope_user_type_office"),
)
```

- [ ] **Step 4: Add migration 029**

Set `revision = "029_station_scope_constraints"` and `down_revision = "028_bound_active_ocr_jobs"`. The upgrade must:

1. Normalize recognized `scope_type='office'` aliases with SQL `UPDATE` statements, including straight/curly apostrophe spellings of Pigg's Peak.
2. Raise a PostgreSQL exception with the invalid values if an office row remains blank or outside the nine canonical slugs.
3. Delete duplicate rows while retaining the lowest UUID per `(user_id, scope_type, office_id)`.
4. Add `ck_user_access_scope_office_id` enforcing a non-null catalog value for office rows.
5. Add `uq_user_access_scope_user_type_office`.

The downgrade drops only those two new constraints; normalized values remain canonical.

- [ ] **Step 5: Run model/service and migration-head checks**

Run: `docker compose run --rm api pytest tests/test_business_rbac.py -k 'station_catalog or replace_station' -v`

Run: `docker compose run --rm api alembic heads`

Expected: tests PASS and exactly one head, `029_station_scope_constraints`.

- [ ] **Step 6: Commit the station domain slice**

```bash
git add backend/app/services/stations.py backend/app/models/rbac.py backend/tests/conftest.py backend/tests/test_business_rbac.py backend/alembic/versions/029_add_station_scope_constraints.py
git commit -m "feat: add canonical station assignments"
```

---

### Task 2: Station Administration API and User Responses

**Files:**
- Modify: `backend/app/api/v1/rbac.py`
- Modify: `backend/app/api/v1/users.py`
- Modify: `backend/tests/test_business_rbac.py`
- Modify: `backend/tests/test_auth.py`

**Interfaces:**
- Consumes: `stations.STATIONS`, `stations.assigned_station_ids`, and `stations.replace_station_assignments` from Task 1.
- Produces: `GET /api/v1/rbac/stations -> list[StationResponse]`.
- Produces: `PUT /api/v1/rbac/users/{user_id}/stations -> UserStationsResponse` with `station_ids` and labeled `stations`.
- Produces: `UserResponse.station_ids: list[str]` and `UserResponse.stations: list[StationResponse]`.

- [ ] **Step 1: Write failing station API tests**

Cover the catalog, authorization, replacement, validation, user-list projection, and audit event:

```python
@pytest.mark.asyncio
async def test_system_admin_replaces_multiple_user_stations(client, db_session):
    admin_headers, _ = await register_and_login(client, "station-admin@test.com")
    await set_legacy_role(db_session, "station-admin@test.com", "admin")
    _target_headers, target_id = await register_and_login(client, "assistant-stations@test.com")
    response = await client.put(
        f"/api/v1/rbac/users/{target_id}/stations",
        json={"station_ids": ["mbabane", "piggs_peak"]},
        headers=admin_headers,
    )
    assert response.status_code == 200
    assert response.json()["station_ids"] == ["mbabane", "piggs_peak"]
    users = await client.get("/api/v1/users", headers=admin_headers)
    target = next(item for item in users.json()["users"] if item["id"] == target_id)
    assert target["station_ids"] == ["mbabane", "piggs_peak"]
```

Also assert an ordinary user receives `403`, an unknown station receives `422`, an unknown target receives `404`, and the `station.assignments_replaced` audit metadata contains sorted `previous_stations` and `current_stations`.

- [ ] **Step 2: Run the API tests and verify route/schema failures**

Run: `docker compose run --rm api pytest tests/test_business_rbac.py tests/test_auth.py -k 'station' -v`

Expected: FAIL with missing route or missing response fields.

- [ ] **Step 3: Add station response schemas and endpoints**

Define:

```python
class StationResponse(BaseModel):
    id: str
    label: str

class UserStationUpdateRequest(BaseModel):
    station_ids: list[str] = Field(default_factory=list)

class UserStationsResponse(BaseModel):
    user_id: str
    station_ids: list[str]
    stations: list[StationResponse]
```

`GET /rbac/stations` requires authentication. `PUT /rbac/users/{user_id}/stations` requires `roles.assign`, verifies that the active target user exists, delegates normalization/replacement to the station service, writes an audit entry, commits once, and returns stations in catalog order.

- [ ] **Step 4: Project assignments through user administration**

Extend `UserResponse` with defaulted `station_ids` and `stations`. Update `user_response()` to query assignments once per returned user and map labels from the catalog. Leave `/users/search` defaults empty because that endpoint serves share-recipient lookup rather than administration.

- [ ] **Step 5: Run the station API and existing user-management tests**

Run: `docker compose run --rm api pytest tests/test_business_rbac.py tests/test_auth.py -v`

Expected: PASS.

- [ ] **Step 6: Commit the administration API slice**

```bash
git add backend/app/api/v1/rbac.py backend/app/api/v1/users.py backend/tests/test_business_rbac.py backend/tests/test_auth.py
git commit -m "feat: administer assistant master stations"
```

---

### Task 3: Action-Aware Document Policy Core

**Files:**
- Create: `backend/app/services/document_access.py`
- Modify: `backend/app/services/permissions.py`
- Modify: `backend/app/services/rbac.py`
- Create: `backend/tests/test_document_role_access.py`

**Interfaces:**
- Consumes: effective role slugs from `rbac.py` and assigned station IDs/normalization from `stations.py`.
- Produces: `DocumentAction`, a `Literal` containing `discover`, `traverse`, `view`, `preview`, `download`, `upload_version`, `rename`, `move`, `move_into`, `share`, `trash`, `restore`, `permanent_delete`, `transfer_ownership`, and `upload_new`.
- Produces: `AutomaticScope`, a `Literal["global", "station", "traversal"]`.
- Produces: `AccessDecision(allowed: bool, source: str | None, automatic_scope: AutomaticScope | None)`.
- Produces: `automatic_scope(db, user, resource_type, resource_id, include_deleted=False) -> AutomaticScope | None`.
- Produces: `can_perform_action(db, user, resource_type, resource_id, action, include_deleted=False) -> bool`.
- Produces: `require_action(db, user, resource_type, resource_id, action, include_deleted=False) -> AccessDecision`.

- [ ] **Step 1: Write failing global and station policy tests**

Create fixtures that build two estate roots in one workspace, one with `region_office="mbabane"` and one with `region_office="siteki"`, plus a generic upload folder. Assert:

```python
assert await permissions.can_perform_action(db, master, "file", generic_file.id, "share")
assert not await permissions.can_perform_action(db, master, "folder", generic_folder.id, "upload_new")
assert await permissions.can_perform_action(db, assistant, "file", mbabane_file.id, "move")
assert not await permissions.can_perform_action(db, assistant, "file", siteki_file.id, "view")
assert await permissions.can_perform_action(db, assistant, "folder", estate_container.id, "traverse")
assert not await permissions.can_perform_action(db, assistant, "folder", estate_container.id, "rename")
```

Test all three global role slugs, the legacy `admin` mapping, multiple stations, Pigg's Peak normalization, blank station, invalid station, ordinary explicit sharing outside station, and most-permissive multi-role behavior.

- [ ] **Step 2: Run the policy tests and verify missing interfaces**

Run: `docker compose run --rm api pytest tests/test_document_role_access.py -v`

Expected: FAIL because the action policy does not exist.

- [ ] **Step 3: Implement role/action constants**

In `document_access.py`, define:

```python
GLOBAL_DOCUMENT_ROLES = {"system_administrator", "master", "deputy_master"}
AUTOMATIC_MANAGEMENT_ACTIONS = {
    "discover", "traverse", "view", "preview", "download", "upload_version",
    "rename", "move", "move_into", "share", "trash", "restore",
}
EXPLICIT_ONLY_ACTIONS = {"transfer_ownership", "upload_new"}
```

`permanent_delete` is allowed only when `system_administrator` is effective. It must not fall back to ordinary owner/manager permissions.

Update `rbac.effective_role_slugs()` so legacy `user.role == "admin"` always contributes `system_administrator`, even when that account also has explicit business roles. Preserve the current explicit-role behavior for legacy `editor` and `viewer` accounts so assigning a business role does not silently add Data Capture Officer.

- [ ] **Step 4: Implement resource-to-estate and traversal resolution**

For a file, begin at `FileRecord.folder_id`; for a folder, begin at its own ID. Walk ancestors with cycle protection. If an ancestor equals `EstateFile.folder_id`, normalize that estate's station and compare it with the user's assignments. For traversal-only access, find station-matched estate roots in the same workspace and return `traversal` only when the requested folder is a strict ancestor of at least one root.

For workspaces, return `global` for a global role. Return `traversal` for an Assistant Master only when the workspace contains at least one estate record matching an assigned station. Never turn workspace traversal into inherited ordinary permission.

- [ ] **Step 5: Combine automatic scope with ordinary permissions**

Keep `get_effective_permission()` as the ordinary permission calculator. Add an action-to-base-level map:

```python
BASE_LEVEL_FOR_ACTION = {
    "discover": "viewer", "traverse": "viewer", "view": "viewer",
    "preview": "viewer", "download": "downloader", "upload_version": "editor",
    "rename": "editor", "move": "editor", "move_into": "contributor",
    "share": "manager", "trash": "editor", "restore": "editor",
    "transfer_ownership": "manager", "upload_new": "contributor",
}
```

`can_perform_action()` first handles `permanent_delete` as System Administrator-only. For `transfer_ownership` and `upload_new`, consult only the ordinary permission. For all other actions, allow a sufficient ordinary permission or an automatic scope whose action allowlist contains the action. Build an `AccessDecision` whose `source` is `ordinary`, `global_role`, `station`, or `traversal`. `require_action()` returns that decision on success, raises `404` when the resource is absent or not viewable, and raises `403` when it is visible but the requested action is denied.

- [ ] **Step 6: Run the policy tests**

Run: `docker compose run --rm api pytest tests/test_document_role_access.py -v`

Expected: PASS.

- [ ] **Step 7: Commit the policy core**

```bash
git add backend/app/services/document_access.py backend/app/services/permissions.py backend/app/services/rbac.py backend/tests/test_document_role_access.py
git commit -m "feat: add role and station document policy"
```

---

### Task 4: Discovery, Navigation, Search, Trash, and Estate Visibility

**Files:**
- Modify: `backend/app/services/permissions.py`
- Modify: `backend/app/services/rbac.py`
- Modify: `backend/app/api/v1/workspaces.py`
- Modify: `backend/app/api/v1/folders.py`
- Modify: `backend/app/api/v1/files.py`
- Modify: `backend/app/api/v1/estate_files.py`
- Modify: `backend/tests/test_document_role_access.py`
- Modify: `backend/tests/test_permissions.py`
- Modify: `backend/tests/test_business_rbac.py`

**Interfaces:**
- Consumes: `can_perform_action` and `require_action` from Task 3.
- Preserves: `filter_accessible_files(..., required_level="viewer")`, now backed by the named `view` action for discovery consumers.
- Produces: traversal-filtered folder listing without granting action rights on traversal-only ancestors.

- [ ] **Step 1: Write failing end-to-end discovery tests**

Create one owner, each global role, an Assistant Master assigned to Mbabane, an Assistant Master assigned to Siteki, and an unrelated user. Assert global roles see every workspace and generic/estate file through workspace listing, folder contents, file info, Search, barcode lookup, Starred, and Trash. Assert the Mbabane Assistant sees only the shared estate-container ancestor and Mbabane descendants, not the Siteki sibling or generic upload.

Add a blank-station estate test proving its creator and assigned operational user retain access while Assistant Master does not and the three global roles do.

- [ ] **Step 2: Run discovery tests and capture current denials/leaks**

Run: `docker compose run --rm api pytest tests/test_document_role_access.py tests/test_permissions.py tests/test_business_rbac.py -k 'discover or navigation or search or trash or blank_station or estate_visibility' -v`

Expected: FAIL because current listing uses ordinary resource permissions and Trash is uploader-only.

- [ ] **Step 3: Migrate workspace and folder navigation to named actions**

Update workspace listing to include workspaces where `discover` is allowed. Update workspace root, folder details, contents, tree, and breadcrumbs to accept either direct `view` or traversal as appropriate and filter every returned child with its own `view`/`traverse` decision. Do not call ordinary workspace permission recursively for automatic traversal.

- [ ] **Step 4: Migrate file discovery surfaces**

Make `filter_accessible_files` use `can_perform_action(..., "view")`. Use it consistently for Search, barcode, Starred, indexed-search fallback, and file info. Change file Trash from `uploaded_by == user.id` to all deleted records filtered by `restore`, with `include_deleted=True`. Keep Shared with Me limited to explicit grants.

- [ ] **Step 5: Extend estate-record view scope only**

In `rbac.can_access_estate_file`, evaluate effective roles before the permission-key gate:

```python
if permission_key == "file.view":
    if roles & {"system_administrator", "master", "deputy_master"}:
        return True
    if "assistant_master" in roles and await stations.estate_matches_user_stations(db, user.id, estate_file):
        return True
```

Then run the existing permission and assignment logic unchanged for workflow actions. This makes System Administrator read-only for estate metadata unless another role grants workflow authority.

- [ ] **Step 6: Run discovery and regression suites**

Run: `docker compose run --rm api pytest tests/test_document_role_access.py tests/test_permissions.py tests/test_business_rbac.py tests/test_workspace.py tests/test_file.py tests/test_search.py -v`

Expected: PASS with no sibling-station leakage.

- [ ] **Step 7: Commit the discovery slice**

```bash
git add backend/app/services/permissions.py backend/app/services/rbac.py backend/app/api/v1/workspaces.py backend/app/api/v1/folders.py backend/app/api/v1/files.py backend/app/api/v1/estate_files.py backend/tests/test_document_role_access.py backend/tests/test_permissions.py backend/tests/test_business_rbac.py
git commit -m "feat: expose documents by role and station scope"
```

---

### Task 5: Named Management Actions and Permanent-Delete Boundary

**Files:**
- Modify: `backend/app/api/v1/files.py`
- Modify: `backend/app/api/v1/folders.py`
- Modify: `backend/app/api/v1/permissions.py`
- Modify: `backend/tests/test_document_role_access.py`
- Modify: `backend/tests/test_permissions.py`
- Modify: `backend/tests/test_file.py`

**Interfaces:**
- Consumes: `require_action` from Task 3.
- Preserves: ordinary `require_permission` on new uploads, new folder/path creation, upload sessions, public upload requests, ownership transfer, barcode mutation, metadata mutation, tags, and estate workflow mutations.

- [ ] **Step 1: Write failing action-matrix API tests**

For System Administrator, Master, Deputy Master, and station-matched Assistant Master, exercise file download/preview, version upload, rename, move, permission grant/list/revoke, trash, and restore on another user's file. Assert success for every approved action.

Assert:

```python
assert (await client.delete(f"/api/v1/files/{file_id}/permanent", headers=master_headers)).status_code == 403
assert (await client.delete(f"/api/v1/files/{file_id}/permanent", headers=sysadmin_headers)).status_code == 204
assert (await client.post(f"/api/v1/files/{file_id}/transfer-ownership", json={"new_owner_id": target_id}, headers=master_headers)).status_code == 403
assert (await upload_file(client, assistant_headers, station_folder_id)).status_code in {403, 404}
```

Repeat the permanent-delete boundary for folders and verify a legal hold still returns `409` for System Administrator.

- [ ] **Step 2: Run the action tests and verify existing permission failures**

Run: `docker compose run --rm api pytest tests/test_document_role_access.py tests/test_permissions.py tests/test_file.py -k 'role_action or permanent_delete or explicit_only' -v`

Expected: FAIL because endpoints still request only numeric resource levels.

- [ ] **Step 3: Replace file endpoint checks with named actions**

Map endpoints exactly:

- info, barcode read, version list, star/unstar: `view`;
- download: `download`;
- preview and preview content: `preview`;
- new version: `upload_version`;
- rename/update: `rename`;
- move source: `move`; move destination: `move_into`;
- soft delete: `trash`;
- restore: `restore`;
- permanent delete: `permanent_delete`.

Do not change new-file upload, upload-session creation/completion, version restore, barcode assignment, ownership transfer, tag, metadata, lifecycle, retention, or legal-hold checks unless a test proves they are part of the approved actions.

- [ ] **Step 4: Replace folder and sharing checks with named actions**

Use `view`/`traverse` for folder reads, `rename`, `move`, `move_into`, `trash`, and `restore` for their matching mutations, and `permanent_delete` for permanent folder deletion. In `permissions.py`, use `share` for grant, list, and revoke operations. Keep folder creation/ensure-path and upload-request creation on ordinary contributor permission.

- [ ] **Step 5: Add permanent-delete audit records**

Before deleting database records, add `file.permanently_deleted` or `folder.permanently_deleted` audit entries with actor, resource ID, name, owner/creator ID, and role-derived authorization source. Flush the audit entry before deletion so foreign-key cleanup does not remove it; retain `resource_id` as the deleted UUID.

- [ ] **Step 6: Run action, security, and lifecycle regressions**

Run: `docker compose run --rm api pytest tests/test_document_role_access.py tests/test_permissions.py tests/test_file.py tests/test_security.py tests/test_lifecycle.py tests/test_governance.py tests/test_disposition.py -v`

Expected: PASS; quarantined previews/downloads, legal holds, and lifecycle restrictions remain enforced.

- [ ] **Step 7: Commit the action-enforcement slice**

```bash
git add backend/app/api/v1/files.py backend/app/api/v1/folders.py backend/app/api/v1/permissions.py backend/tests/test_document_role_access.py backend/tests/test_permissions.py backend/tests/test_file.py
git commit -m "feat: enforce role document actions"
```

---

### Task 6: Station Administration Frontend

**Files:**
- Modify: `frontend/src/constants/estateOffices.ts`
- Modify: `frontend/src/types/index.ts:1-30`
- Modify: `frontend/src/api/client.ts:73-98`
- Modify: `frontend/src/pages/AdminUsers.tsx`
- Modify: `frontend/src/pages/Trash.tsx`
- Create: `frontend/src/pages/AdminUsers.test.tsx`
- Create: `frontend/src/pages/Trash.test.tsx`

**Interfaces:**
- Consumes: station catalog and user station fields from Task 2.
- Produces: `Station { id: string; label: string }`.
- Produces: `rbacApi.stations()` and `rbacApi.replaceUserStations(userId: string, stationIds: string[])`.

- [ ] **Step 1: Write failing AdminUsers station tests**

Mock `usersApi.list`, `rbacApi.roles`, `rbacApi.stations`, and `rbacApi.replaceUserStations`. Render `AdminUsers` with `users.view` and `roles.assign`. Verify Pigg's Peak renders, two existing stations are selected, changing the checkboxes and clicking Save calls:

```typescript
expect(rbacApi.replaceUserStations).toHaveBeenCalledWith(
  'assistant-user-id',
  ['mbabane', 'piggs_peak'],
);
```

Also test a rejected save displays `Station assignments could not be saved` and does not discard the server-backed selections.

Add a Trash test that supplies a Master user and proves `Empty Trash` is absent, then supplies a System Administrator user and proves it is available.

- [ ] **Step 2: Run the frontend test and verify missing controls**

Run: `cd frontend && npm test -- src/pages/AdminUsers.test.tsx`

Expected: FAIL because station types, APIs, and controls do not exist.

- [ ] **Step 3: Add types, API calls, and Pigg's Peak capture option**

Add:

```typescript
export interface Station { id: string; label: string }
```

Extend `User` with `station_ids?: string[]` and `stations?: Station[]`. Add `piggs_peak` / `Pigg's Peak` to `ESTATE_OFFICES`. Add client methods:

```typescript
stations: () => api.get('/api/v1/rbac/stations'),
replaceUserStations: (userId: string, stationIds: string[]) =>
  api.put(`/api/v1/rbac/users/${userId}/stations`, { station_ids: stationIds }),
```

- [ ] **Step 4: Add the multi-select station editor**

Load station catalog with users and roles. When the selected user changes, seed local selection from `selectedUser.station_ids`. Render an accessible checkbox fieldset labeled `Station Assignments`, explanatory text that assignments become effective for Assistant Masters, one checkbox per backend station, and a `Save Station Assignments` button. Disable editing the current user's assignments using the existing self-role-change safeguard. On success, show `Station assignments saved` and reload users; on failure, show the exact error from Step 1.

In `Trash.tsx`, use effective role slugs (with legacy `role === 'admin'` compatibility) to render `Empty Trash` only for a System Administrator. Keep Restore available for every returned item because the backend Trash list is already filtered by the `restore` action.

- [ ] **Step 5: Run frontend tests and production build**

Run: `cd frontend && npm test -- src/pages/AdminUsers.test.tsx src/pages/Trash.test.tsx src/context/AuthContext.test.tsx`

Run: `cd frontend && npm run build`

Expected: tests PASS and TypeScript/Vite build succeeds.

- [ ] **Step 6: Commit the frontend slice**

```bash
git add frontend/src/constants/estateOffices.ts frontend/src/types/index.ts frontend/src/api/client.ts frontend/src/pages/AdminUsers.tsx frontend/src/pages/AdminUsers.test.tsx frontend/src/pages/Trash.tsx frontend/src/pages/Trash.test.tsx
git commit -m "feat: manage assistant master stations"
```

---

### Task 7: Documentation, Full Verification, and Running-App Deployment

**Files:**
- Modify: `docs/rbac-design.md`
- Modify: `docs/application-guide.md`
- Modify: `docs/docuvault-user-technical-manual.md`
- Modify only if test evidence requires it: files already listed in Tasks 1-6

**Interfaces:**
- Consumes: all completed backend and frontend behavior.
- Produces: operator instructions for assigning stations and a verified running deployment at Alembic head 029.

- [ ] **Step 1: Update RBAC and operator documentation**

Replace the old System Administrator “no estate content” statement with the approved distinction: global read/manage access to uploaded documents and read-only estate metadata, but no estate workflow mutation without another role. Document the permanent-delete boundary, multi-station Assistant Master scope, blank-station correction exception, Pigg's Peak, explicit-share behavior, and Users and Roles assignment procedure.

- [ ] **Step 2: Run backend formatting/static checks available in the repository**

Run: `docker compose run --rm api python -m compileall app tests`

Run: `docker compose run --rm api alembic heads`

Expected: compile succeeds and the only head is `029_station_scope_constraints`.

- [ ] **Step 3: Run the complete backend suite**

Run: `docker compose run --rm api pytest -q`

Expected: all tests PASS. Any unrelated pre-existing failure must be recorded with its exact test name and reproduced before changing code outside this plan.

- [ ] **Step 4: Run the complete frontend suite and build**

Run: `cd frontend && npm test`

Run: `cd frontend && npm run build`

Expected: all tests PASS and the production bundle builds.

- [ ] **Step 5: Review the scoped diff and commit documentation/final fixes**

Run: `git diff --check`

Run: `git status --short`

Confirm unrelated pre-existing changes are neither staged nor modified by this work, then commit only plan-scope files:

```bash
git add docs/rbac-design.md docs/application-guide.md docs/docuvault-user-technical-manual.md
git commit -m "docs: explain role and station file access"
```

- [ ] **Step 6: Rebuild and restart only application services**

Record the pre-deployment state:

```bash
docker compose ps
```

Then rebuild/restart API, Celery workers, and frontend; the API container applies Alembic head 029 before serving:

```bash
docker compose up -d --build api celery celery-beat frontend
```

Do not recreate PostgreSQL, MinIO, Redis, or OpenSearch unless Docker Compose determines a declared dependency change requires it.

- [ ] **Step 7: Verify migration and health in the running application**

Run:

```bash
docker compose exec api alembic current
docker compose ps
curl --fail http://127.0.0.1:8001/ready
curl --fail http://127.0.0.1:5173/
```

Expected: Alembic reports `029_station_scope_constraints (head)`, API/frontend containers are healthy, `/ready` succeeds, and the frontend returns HTML.

- [ ] **Step 8: Perform authorization smoke tests**

Using disposable test users or the automated API fixture—not existing production documents—verify:

1. A System Administrator can open another user's generic upload and permanently delete a disposable trashed file.
2. A Master and Deputy Master can manage that upload but receive `403` on permanent deletion.
3. An Assistant Master assigned Mbabane can manage a disposable Mbabane estate scan, cannot discover a Siteki scan, and still sees an explicitly shared generic document.
4. Removing the Mbabane assignment revokes station access on the next request.

- [ ] **Step 9: Commit any smoke-test documentation correction and report deployment state**

If Step 8 required documentation-only clarification, commit only that documentation. Report the deployed commit IDs, migration revision, test totals, container health, and any Assistant Master accounts still awaiting station assignment.
