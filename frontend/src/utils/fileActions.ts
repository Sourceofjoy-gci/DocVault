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
