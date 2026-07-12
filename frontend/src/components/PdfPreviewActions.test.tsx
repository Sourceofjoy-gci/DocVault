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

    expect(screen.getByRole('toolbar', { name: 'PDF actions' })).toBeTruthy();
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
    expect(downloadButton.getAttribute('aria-label')).toBe('Downloading PDF');
    expect(downloadButton.getAttribute('aria-busy')).toBe('true');

    await act(async () => finishDownload?.());
    await waitFor(() => expect(downloadButton.disabled).toBe(false));
    expect(downloadButton.getAttribute('aria-label')).toBe('Download PDF');
    expect(downloadButton.getAttribute('aria-busy')).toBe('false');
  });
});
