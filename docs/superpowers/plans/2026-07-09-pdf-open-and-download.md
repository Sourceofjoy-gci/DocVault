# PDF Open and Download Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add accessible PDF actions that open the authenticated preview in a full browser tab or download the original file.

**Architecture:** Keep the backend unchanged. Reuse the object URL already owned by `PreviewPane` for browser opening, use the existing authenticated download request for downloads, and isolate browser side effects in a small tested utility. Render a focused PDF action component from `PreviewPane` so busy-state and accessibility behavior can be tested independently.

**Tech Stack:** React 18, TypeScript 5.6, Vite 6, Axios, Vitest 3, Testing Library, jsdom, Lucide React, CSS.

## Global Constraints

- Show the new actions only for `application/pdf` previews.
- **Open in browser** must reuse the loaded preview object URL and must not request the PDF again.
- **Download** must use the existing authenticated `/api/v1/files/{id}` request and preserve the original filename.
- Existing permissions, quarantine checks, and data-protection restrictions must remain enforced by the backend.
- Do not add a desktop wrapper, custom protocol, service worker, browser extension, or backend route.
- Preserve all pre-existing uncommitted changes. Because the required existing files are already dirty, do not create implementation commits that would capture unrelated user work; leave the implementation diff for the user to commit intentionally.

---

## File Structure

- Create `frontend/vitest.config.ts`: isolated frontend test-runner configuration.
- Create `frontend/src/utils/fileActions.ts`: browser new-tab and Blob-download side effects only.
- Create `frontend/src/utils/fileActions.test.ts`: unit coverage for opener isolation, blocked tabs, filenames, and URL cleanup.
- Create `frontend/src/components/PdfPreviewActions.tsx`: PDF action toolbar and duplicate-download guard.
- Create `frontend/src/components/PdfPreviewActions.test.tsx`: component behavior and accessibility coverage.
- Modify `frontend/src/components/PreviewPane.tsx`: PDF-only integration, authenticated download orchestration, and toast feedback.
- Modify `frontend/src/styles.css`: restrained action-bar styling, focus, hover, and disabled states.
- Modify `frontend/package.json` and `frontend/package-lock.json`: test scripts and compatible frontend test dependencies.

### Task 1: Browser file actions with a frontend test harness

**Files:**
- Create: `frontend/vitest.config.ts`
- Create: `frontend/src/utils/fileActions.test.ts`
- Create: `frontend/src/utils/fileActions.ts`
- Modify: `frontend/package.json`
- Modify: `frontend/package-lock.json`

**Interfaces:**
- Produces: `openPdfInNewTab(url: string, openWindow?: OpenWindow): boolean`
- Produces: `downloadBlob(blob: Blob, filename: string, environment?: DownloadEnvironment): void`
- Consumes: browser `window.open`, `URL.createObjectURL`, `URL.revokeObjectURL`, and a temporary anchor.

- [ ] **Step 1: Add the test runner without replacing existing package changes**

Run from `frontend`:

```powershell
npm.cmd install --save-dev vitest@3.2.4 jsdom@26.1.0 @testing-library/react@16.3.0
```

Add these scripts alongside the existing `dev`, `build`, and `preview` scripts in `package.json`:

```json
"test": "vitest run",
"test:watch": "vitest"
```

Create `vitest.config.ts`:

```ts
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

export default defineConfig({
  plugins: [react()],
  test: {
    environment: 'jsdom',
  },
});
```

- [ ] **Step 2: Write the failing browser-action tests**

Create `src/utils/fileActions.test.ts`:

```ts
import { describe, expect, it, vi } from 'vitest';
import {
  downloadBlob,
  openPdfInNewTab,
  type DownloadEnvironment,
  type OpenWindow,
} from './fileActions';

describe('openPdfInNewTab', () => {
  it('opens the preview URL in a new tab and isolates the opener', () => {
    const openedWindow = { opener: {} } as Window;
    const openWindow = vi.fn<OpenWindow>(() => openedWindow);

    expect(openPdfInNewTab('blob:preview', openWindow)).toBe(true);
    expect(openWindow).toHaveBeenCalledWith('blob:preview', '_blank');
    expect(openedWindow.opener).toBeNull();
  });

  it('reports when the browser blocks the new tab', () => {
    const openWindow = vi.fn<OpenWindow>(() => null);

    expect(openPdfInNewTab('blob:preview', openWindow)).toBe(false);
  });
});

describe('downloadBlob', () => {
  it('downloads with the original filename and revokes the object URL', () => {
    const click = vi.fn();
    const remove = vi.fn();
    const anchor = {
      href: '',
      download: '',
      rel: '',
      style: { display: '' },
      click,
      remove,
    } as unknown as HTMLAnchorElement;
    const appendAnchor = vi.fn();
    const revokeObjectUrl = vi.fn();
    const environment: DownloadEnvironment = {
      createObjectUrl: vi.fn(() => 'blob:download'),
      revokeObjectUrl,
      createAnchor: vi.fn(() => anchor),
      appendAnchor,
      scheduleCleanup: (callback) => callback(),
    };
    const blob = new Blob(['pdf'], { type: 'application/pdf' });

    downloadBlob(blob, 'estate-file.pdf', environment);

    expect(environment.createObjectUrl).toHaveBeenCalledWith(blob);
    expect(anchor.href).toBe('blob:download');
    expect(anchor.download).toBe('estate-file.pdf');
    expect(anchor.rel).toBe('noopener');
    expect(appendAnchor).toHaveBeenCalledWith(anchor);
    expect(click).toHaveBeenCalledOnce();
    expect(remove).toHaveBeenCalledOnce();
    expect(revokeObjectUrl).toHaveBeenCalledWith('blob:download');
  });
});
```

- [ ] **Step 3: Run the focused test and confirm RED**

Run:

```powershell
npm.cmd test -- src/utils/fileActions.test.ts
```

Expected: FAIL because `src/utils/fileActions.ts` does not exist.

- [ ] **Step 4: Implement the minimal browser-action utility**

Create `src/utils/fileActions.ts`:

```ts
export type OpenWindow = (url?: string | URL, target?: string) => Window | null;

export interface DownloadEnvironment {
  createObjectUrl: (blob: Blob) => string;
  revokeObjectUrl: (url: string) => void;
  createAnchor: () => HTMLAnchorElement;
  appendAnchor: (anchor: HTMLAnchorElement) => void;
  scheduleCleanup: (callback: () => void) => void;
}

const browserDownloadEnvironment: DownloadEnvironment = {
  createObjectUrl: (blob) => URL.createObjectURL(blob),
  revokeObjectUrl: (url) => URL.revokeObjectURL(url),
  createAnchor: () => document.createElement('a'),
  appendAnchor: (anchor) => document.body.appendChild(anchor),
  scheduleCleanup: (callback) => window.setTimeout(callback, 0),
};

export function openPdfInNewTab(
  url: string,
  openWindow: OpenWindow = window.open.bind(window),
): boolean {
  const openedWindow = openWindow(url, '_blank');
  if (!openedWindow) return false;
  openedWindow.opener = null;
  return true;
}

export function downloadBlob(
  blob: Blob,
  filename: string,
  environment: DownloadEnvironment = browserDownloadEnvironment,
): void {
  const url = environment.createObjectUrl(blob);
  const anchor = environment.createAnchor();
  anchor.href = url;
  anchor.download = filename;
  anchor.rel = 'noopener';
  anchor.style.display = 'none';
  environment.appendAnchor(anchor);
  anchor.click();
  anchor.remove();
  environment.scheduleCleanup(() => environment.revokeObjectUrl(url));
}
```

- [ ] **Step 5: Run the focused test and confirm GREEN**

Run:

```powershell
npm.cmd test -- src/utils/fileActions.test.ts
```

Expected: 3 tests pass with no warnings.

- [ ] **Step 6: Review the task diff without committing unrelated work**

Run:

```powershell
git diff --check -- frontend/package.json frontend/package-lock.json frontend/vitest.config.ts frontend/src/utils/fileActions.ts frontend/src/utils/fileActions.test.ts
git status --short
```

Expected: no whitespace errors; only the intended new utility/test/config plus pre-existing user changes remain uncommitted.

### Task 2: Accessible PDF action toolbar

**Files:**
- Create: `frontend/src/components/PdfPreviewActions.test.tsx`
- Create: `frontend/src/components/PdfPreviewActions.tsx`

**Interfaces:**
- Consumes: `previewUrl: string | null`, `onOpen(url: string): void`, `onDownload(): Promise<void>`.
- Produces: `isPdfMimeType(mimeType?: string | null): boolean`.
- Produces: default `PdfPreviewActions` component with internal duplicate-download protection.

- [ ] **Step 1: Write the failing component tests**

Create `src/components/PdfPreviewActions.test.tsx`:

```tsx
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import PdfPreviewActions, { isPdfMimeType } from './PdfPreviewActions';

afterEach(cleanup);

describe('isPdfMimeType', () => {
  it('matches PDFs without treating other previews as PDFs', () => {
    expect(isPdfMimeType('application/pdf')).toBe(true);
    expect(isPdfMimeType('image/png')).toBe(false);
    expect(isPdfMimeType(undefined)).toBe(false);
  });
});

describe('PdfPreviewActions', () => {
  it('disables browser opening until a preview URL is ready', () => {
    const onOpen = vi.fn();
    const { rerender } = render(
      <PdfPreviewActions previewUrl={null} onOpen={onOpen} onDownload={vi.fn()} />,
    );
    const openButton = screen.getByRole('button', { name: 'Open PDF in browser' }) as HTMLButtonElement;

    expect(openButton.disabled).toBe(true);

    rerender(
      <PdfPreviewActions previewUrl="blob:preview" onOpen={onOpen} onDownload={vi.fn()} />,
    );
    fireEvent.click(openButton);

    expect(openButton.disabled).toBe(false);
    expect(onOpen).toHaveBeenCalledWith('blob:preview');
  });

  it('prevents duplicate downloads while one is in progress', async () => {
    let finishDownload: (() => void) | undefined;
    const onDownload = vi.fn(() => new Promise<void>((resolve) => {
      finishDownload = resolve;
    }));
    render(
      <PdfPreviewActions previewUrl="blob:preview" onOpen={vi.fn()} onDownload={onDownload} />,
    );
    const downloadButton = screen.getByRole('button', { name: 'Download PDF' }) as HTMLButtonElement;

    fireEvent.click(downloadButton);
    fireEvent.click(downloadButton);

    expect(onDownload).toHaveBeenCalledOnce();
    expect(downloadButton.disabled).toBe(true);
    expect(downloadButton.textContent).toContain('Downloading');

    await act(async () => finishDownload?.());
    await waitFor(() => expect(downloadButton.disabled).toBe(false));
  });
});
```

- [ ] **Step 2: Run the focused test and confirm RED**

Run:

```powershell
npm.cmd test -- src/components/PdfPreviewActions.test.tsx
```

Expected: FAIL because `PdfPreviewActions.tsx` does not exist.

- [ ] **Step 3: Implement the minimal action toolbar**

Create `src/components/PdfPreviewActions.tsx`:

```tsx
import { useRef, useState } from 'react';
import { Download, ExternalLink } from 'lucide-react';

interface PdfPreviewActionsProps {
  previewUrl: string | null;
  onOpen: (url: string) => void;
  onDownload: () => Promise<void>;
}

export function isPdfMimeType(mimeType?: string | null): boolean {
  return mimeType === 'application/pdf';
}

export default function PdfPreviewActions({
  previewUrl,
  onOpen,
  onDownload,
}: PdfPreviewActionsProps) {
  const downloadInProgress = useRef(false);
  const [isDownloading, setIsDownloading] = useState(false);

  const handleDownload = async () => {
    if (downloadInProgress.current) return;
    downloadInProgress.current = true;
    setIsDownloading(true);
    try {
      await onDownload();
    } finally {
      downloadInProgress.current = false;
      setIsDownloading(false);
    }
  };

  return (
    <div className="docuvault-pdf-actions" aria-label="PDF actions">
      <button
        type="button"
        className="docuvault-pdf-action"
        onClick={() => previewUrl && onOpen(previewUrl)}
        disabled={!previewUrl}
        aria-label="Open PDF in browser"
        title="Open PDF in a new browser tab"
      >
        <ExternalLink size={15} aria-hidden="true" />
        <span>Open in browser</span>
      </button>
      <button
        type="button"
        className="docuvault-pdf-action docuvault-pdf-action-primary"
        onClick={() => void handleDownload()}
        disabled={isDownloading}
        aria-label="Download PDF"
        title="Download PDF"
      >
        <Download size={15} aria-hidden="true" />
        <span>{isDownloading ? 'Downloading...' : 'Download'}</span>
      </button>
    </div>
  );
}
```

- [ ] **Step 4: Run the focused test and confirm GREEN**

Run:

```powershell
npm.cmd test -- src/components/PdfPreviewActions.test.tsx
```

Expected: 3 tests pass with no React warnings.

- [ ] **Step 5: Review the task diff**

Run:

```powershell
git diff --check -- frontend/src/components/PdfPreviewActions.tsx frontend/src/components/PdfPreviewActions.test.tsx
```

Expected: no whitespace errors.

### Task 3: Integrate actions into the PDF preview pane

**Files:**
- Modify: `frontend/src/components/PreviewPane.tsx:1-190`
- Modify: `frontend/src/styles.css:130-140`

**Interfaces:**
- Consumes: `PdfPreviewActions`, `isPdfMimeType`, `openPdfInNewTab`, `downloadBlob`, `filesApi.download`, and `toast.error`.
- Produces: PDF-only action bar immediately above the embedded preview.

- [ ] **Step 1: Add the PreviewPane orchestration**

Add imports to `PreviewPane.tsx`:

```tsx
import toast from 'react-hot-toast';
import PdfPreviewActions, { isPdfMimeType } from './PdfPreviewActions';
import { downloadBlob, openPdfInNewTab } from '../utils/fileActions';
```

Replace the inline MIME comparison with:

```tsx
const isPdf = isPdfMimeType(file.mime_type);
```

Add these handlers after the preview-loading effect:

```tsx
const handleOpenPdf = (url: string) => {
  if (!openPdfInNewTab(url)) {
    toast.error('Could not open a new tab. Allow pop-ups for DocuVault and try again.');
  }
};

const handleDownloadPdf = async () => {
  try {
    const response = await filesApi.download(file.id);
    const blob = response.data instanceof Blob
      ? response.data
      : new Blob([response.data], { type: file.mime_type });
    downloadBlob(blob, file.name);
  } catch {
    toast.error('PDF could not be downloaded. Check your access and try again.');
  }
};
```

Render the action bar immediately before `{renderPreview()}`:

```tsx
{isPdf && (
  <PdfPreviewActions
    previewUrl={previewLoading || previewError ? null : previewUrl}
    onOpen={handleOpenPdf}
    onDownload={handleDownloadPdf}
  />
)}
```

- [ ] **Step 2: Add restrained action-bar styles**

Add after `.docuvault-preview-pane` in `styles.css`:

```css
.docuvault-pdf-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  padding: 12px 16px 0;
}

.docuvault-pdf-action {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  min-height: 34px;
  padding: 7px 10px;
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  background: #fff;
  color: #334155;
  font: inherit;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: border-color 140ms ease, background-color 140ms ease, color 140ms ease;
}

.docuvault-pdf-action:hover:not(:disabled) {
  border-color: #94a3b8;
  background: #f8fafc;
}

.docuvault-pdf-action:focus-visible {
  outline: 2px solid #2563eb;
  outline-offset: 2px;
}

.docuvault-pdf-action-primary {
  border-color: #2563eb;
  background: #2563eb;
  color: #fff;
}

.docuvault-pdf-action-primary:hover:not(:disabled) {
  border-color: #1d4ed8;
  background: #1d4ed8;
}

.docuvault-pdf-action:disabled {
  cursor: not-allowed;
  opacity: 0.5;
}
```

- [ ] **Step 3: Run all frontend tests**

Run from `frontend`:

```powershell
npm.cmd test
```

Expected: 6 tests pass across 2 test files with no warnings.

- [ ] **Step 4: Run the production build**

Run:

```powershell
npm.cmd run build
```

Expected: TypeScript and Vite complete with exit code 0.

- [ ] **Step 5: Review the integrated diff without committing unrelated work**

Run from the repository root:

```powershell
git diff --check -- frontend/package.json frontend/package-lock.json frontend/vitest.config.ts frontend/src/utils/fileActions.ts frontend/src/utils/fileActions.test.ts frontend/src/components/PdfPreviewActions.tsx frontend/src/components/PdfPreviewActions.test.tsx frontend/src/components/PreviewPane.tsx frontend/src/styles.css
git status --short
```

Expected: no whitespace errors. Pre-existing modified and untracked files remain present and uncommitted.

### Task 4: Browser acceptance check

**Files:**
- Verify only; no source changes expected.

**Interfaces:**
- Consumes: running DocuVault frontend and an authenticated PDF record.
- Produces: visual and interaction evidence for the user-facing feature.

- [ ] **Step 1: Start or reuse the local frontend**

Run from `frontend` if the app is not already available:

```powershell
npm.cmd run dev -- --host 127.0.0.1
```

Expected: Vite reports a local URL, normally `http://127.0.0.1:3000`.

- [ ] **Step 2: Verify the PDF action flow in a browser**

Open a PDF in the file repository and verify:

1. the mini preview still renders;
2. **Open in browser** is visible and opens the same PDF in a full browser tab;
3. **Download** uses the original filename;
4. the download action shows `Downloading...` and cannot be triggered twice while pending;
5. the controls can be reached and activated with the keyboard;
6. an image or unsupported file does not show the PDF action bar;
7. the action bar remains aligned and readable at desktop and narrow preview widths.

- [ ] **Step 3: Run fresh completion verification**

Run from `frontend`:

```powershell
npm.cmd test
npm.cmd run build
```

Expected: all tests pass and the production build exits 0 immediately before reporting completion.
