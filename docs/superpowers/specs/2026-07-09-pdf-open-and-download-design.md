# PDF Open and Download Design

## Goal

Let a user viewing a PDF in DocuVault's compact preview pane either open the authenticated PDF in a full browser tab or download the original file so it can be opened with the operating system's default PDF application.

## Scope

This change applies to PDF files displayed by `PreviewPane`. It adds two application-owned actions above the embedded preview:

- **Open in browser** opens the already-loaded PDF preview in a new browser tab.
- **Download** retrieves the file through the existing authenticated download endpoint and saves it with its original filename.

The download action does not attempt to launch a native application from the browser. After download, opening the file is handled by the user's browser and operating-system preferences.

Images and unsupported file types retain their current preview behavior. Existing context-menu actions are unchanged.

## Architecture

### Preview lifecycle

`PreviewPane` already requests preview content with the authenticated Axios client and converts the response Blob into an object URL. The new browser-open action reuses that object URL rather than requesting the PDF a second time.

The object URL remains owned by `PreviewPane` and is revoked by its existing effect cleanup when the selected file changes or the pane unmounts.

### Browser-open action

For a PDF with a ready preview URL, selecting **Open in browser** calls the browser's new-tab API with the object URL. The new tab uses the browser's built-in PDF viewer. The action is disabled while the preview is loading or unavailable.

If the browser refuses to create a tab, DocuVault displays a concise error toast telling the user to allow pop-ups for the site.

### Download action

Selecting **Download** uses the existing authenticated file-download endpoint, creates a short-lived object URL for the returned Blob, activates a temporary anchor with the original filename, and revokes the URL after the download has been initiated.

The action respects existing downloader permissions, quarantine checks, and data-protection rules because those controls remain enforced by the backend endpoint. A failed download displays a concise error toast and leaves the preview open.

## Interface

A compact action bar appears immediately above the embedded PDF preview. It contains:

- an external-link icon and the label **Open in browser**;
- a download icon and the label **Download**.

The controls follow DocuVault's restrained white, slate, and blue visual system. They remain visually secondary to the selected filename, have visible keyboard focus, and expose descriptive accessible names. Download shows a busy/disabled state while its request is in progress so repeated clicks cannot start duplicate downloads.

## Component boundaries

- `PreviewPane` decides when PDF actions are visible and manages loading and error feedback.
- A small browser-file action utility owns new-tab creation and Blob download mechanics. Keeping browser side effects outside the component makes URL creation, filename preservation, and cleanup directly testable.
- `filesApi` continues to provide the authenticated preview and download requests without a new backend route.

## Error handling

- Preview loading or failure disables **Open in browser**.
- A blocked new tab produces a pop-up guidance toast.
- A failed authenticated download produces a download error toast.
- Existing backend permission and data-protection errors are not bypassed or replaced.
- Object URLs created specifically for downloads are revoked after the browser receives the click.

## Testing

Frontend tests will cover:

1. opening a ready PDF object URL in a new tab with opener isolation;
2. reporting failure when the browser blocks the new tab;
3. downloading a Blob with the original filename;
4. revoking the temporary download URL;
5. showing PDF actions only for PDF previews;
6. disabling the browser-open action until the preview is ready;
7. preventing duplicate downloads while one is in progress.

The existing backend preview and download tests remain the source of truth for authentication, content disposition, permissions, quarantine, and data-protection enforcement. The final verification includes the focused frontend tests and the frontend production build.

## Non-goals

- Launching an installed PDF application directly from the web page.
- Adding a desktop wrapper, custom URL protocol, service worker, or browser extension.
- Changing PDF rendering, storage, permissions, or backend streaming behavior.
- Redesigning the file list, context menu, or inspector tabs.
