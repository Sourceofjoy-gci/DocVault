# Estate Digitisation Reporting Module Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a practical estate file digitisation reporting module over the existing estate capture records and uploaded scan folders.

**Architecture:** Backend report endpoints will derive dashboard, table, exception, export, and file-summary data from `EstateFile.metadata`, generated scan folder IDs, `FileRecord`, `Folder`, `User`, and `AuditEntry`. The frontend will add a dedicated `EstateReports` workspace with shared filters, summary cards, report tabs, sortable-looking operational tables, CSV export, print/PDF support, and file-level summary drawer.

**Tech Stack:** FastAPI, SQLAlchemy async ORM, Pydantic-style JSON responses, pytest/httpx, React 18, Vite, TypeScript, Axios.

---

### Task 1: Backend Report Contracts

**Files:**
- Modify: `backend/tests/test_reports.py`

- [ ] **Step 1: Write failing tests**

Add tests that create estate files through `/api/v1/estate-files`, upload scans into generated scan folders, and assert these endpoints exist:

```python
GET /api/v1/reports/estate/dashboard
GET /api/v1/reports/estate/file-status
GET /api/v1/reports/estate/scanned-documents
GET /api/v1/reports/estate/document-index
GET /api/v1/reports/estate/beneficiary-register
GET /api/v1/reports/estate/quality-check
GET /api/v1/reports/estate/verification
GET /api/v1/reports/estate/officer-productivity
GET /api/v1/reports/estate/physical-file-tracking
GET /api/v1/reports/estate/exceptions
GET /api/v1/reports/estate/files/{estate_file_id}/digitisation-summary
GET /api/v1/reports/estate/export.csv?report=file-status
```

- [ ] **Step 2: Verify tests fail**

Run:

```powershell
python -m pytest backend/tests/test_reports.py -k estate_digitisation -q
```

Expected: FAIL with 404 responses for missing estate report endpoints.

### Task 2: Backend Estate Report Builder

**Files:**
- Modify: `backend/app/api/v1/reports.py`

- [ ] **Step 1: Implement helper functions**

Add helper functions to load estate files, count scan uploads by generated folder IDs, derive scan quality, derive verification status, detect duplicate identifiers, generate action-required text, and build exception rows.

- [ ] **Step 2: Implement report endpoints**

Add the estate report endpoints listed in Task 1. Keep endpoints read-only except CSV export audit logging.

- [ ] **Step 3: Verify backend tests pass**

Run:

```powershell
python -m pytest backend/tests/test_reports.py -k estate_digitisation -q
```

Expected: PASS for all estate digitisation report tests.

### Task 3: Frontend API Types and Client

**Files:**
- Modify: `frontend/src/types/index.ts`
- Modify: `frontend/src/api/client.ts`

- [ ] **Step 1: Add reporting types**

Add TypeScript interfaces for report filters, summary cards, dashboard widgets, file status rows, scan rows, index rows, beneficiary rows, quality rows, verification rows, productivity rows, tracking rows, exception rows, and file summaries.

- [ ] **Step 2: Add API client functions**

Add `reportsApi.estateDashboard`, `reportsApi.estateFileStatus`, `reportsApi.estateScannedDocuments`, `reportsApi.estateDocumentIndex`, `reportsApi.estateBeneficiaryRegister`, `reportsApi.estateQualityCheck`, `reportsApi.estateVerification`, `reportsApi.estateOfficerProductivity`, `reportsApi.estatePhysicalTracking`, `reportsApi.estateExceptions`, `reportsApi.estateDigitisationSummary`, and `reportsApi.estateExportCsv`.

### Task 4: Frontend Estate Reports Workspace

**Files:**
- Create: `frontend/src/pages/EstateReports.tsx`
- Modify: `frontend/src/App.tsx`
- Modify: `frontend/src/components/Layout.tsx`
- Modify: `frontend/src/styles.css`

- [ ] **Step 1: Build the report page**

Create a first-screen reporting dashboard with summary cards, filter controls, report tabs, tables, action-required chips, export buttons, print/PDF controls, and summary drawer.

- [ ] **Step 2: Wire routing and navigation**

Add `/estate-reports` route and sidebar link near Estate Capture.

- [ ] **Step 3: Add CSS**

Add responsive government-style reporting styles using white, beige, muted red, grey, dark text, and restrained status colours.

### Task 5: Verification

**Files:**
- Verify: backend tests
- Verify: frontend TypeScript build

- [ ] **Step 1: Run backend focused tests**

Run:

```powershell
python -m pytest backend/tests/test_reports.py -k estate_digitisation -q
```

- [ ] **Step 2: Run frontend build**

Run:

```powershell
npm run build
```

from `frontend`.

- [ ] **Step 3: Review diff**

Run:

```powershell
git status --short
git diff -- backend/app/api/v1/reports.py backend/tests/test_reports.py frontend/src/App.tsx frontend/src/api/client.ts frontend/src/components/Layout.tsx frontend/src/pages/EstateReports.tsx frontend/src/styles.css frontend/src/types/index.ts
```

