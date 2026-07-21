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
