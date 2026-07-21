import { act, cleanup, render, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { filesApi } from '../api/client';
import type { FileRecord } from '../types';
import PreviewPane from './PreviewPane';

const { downloadBlobMock, openPdfInNewTabMock, pdfActionProps, toastErrorMock } = vi.hoisted(() => ({
  downloadBlobMock: vi.fn(),
  openPdfInNewTabMock: vi.fn(),
  pdfActionProps: vi.fn(),
  toastErrorMock: vi.fn(),
}));

vi.mock('../api/client', () => ({
  activityApi: { file: vi.fn() },
  filesApi: {
    download: vi.fn(),
    previewContent: vi.fn(),
    restoreVersion: vi.fn(),
    versions: vi.fn(),
  },
}));

vi.mock('react-hot-toast', () => ({
  default: { error: toastErrorMock },
}));

vi.mock('../utils/fileActions', () => ({
  downloadBlob: downloadBlobMock,
  openPdfInNewTab: openPdfInNewTabMock,
}));

vi.mock('./PdfPreviewActions', () => ({
  default: (props: { previewUrl: string | null }) => {
    pdfActionProps(props);
    return null;
  },
  isPdfMimeType: (mimeType?: string | null) => mimeType === 'application/pdf',
}));

vi.mock('./MetadataPanel', () => ({ default: () => null }));
vi.mock('./TagEditor', () => ({ default: () => null }));
vi.mock('./LegalHoldPanel', () => ({ default: () => null }));
vi.mock('./CommentsPanel', () => ({ default: () => null }));
vi.mock('./LifecyclePanel', () => ({ default: () => null }));
vi.mock('./DataProtectionPanel', () => ({ default: () => null }));
vi.mock('./BarcodePanel', () => ({ default: () => null }));
vi.mock('./OwnershipTransferDialog', () => ({ default: () => null }));

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

function previewFile(id: string, mimeType = 'application/pdf'): FileRecord {
  return {
    id,
    name: mimeType === 'application/pdf' ? `${id}.pdf` : `${id}.png`,
    mime_type: mimeType,
    size_bytes: 4,
    uploaded_by: 'user-id',
    created_at: '2026-07-09T00:00:00Z',
    updated_at: '2026-07-09T00:00:00Z',
    current_version_id: 'version-id',
  } as FileRecord;
}

function stubPreviewUrl(...urls: string[]) {
  vi.stubGlobal('URL', {
    createObjectURL: vi.fn()
      .mockReturnValueOnce(urls[0])
      .mockReturnValueOnce(urls[1]),
    revokeObjectURL: vi.fn(),
  });
}

function latestPdfActionProps() {
  const lastCall = pdfActionProps.mock.calls[pdfActionProps.mock.calls.length - 1]?.[0];
  return lastCall as {
    previewUrl: string | null;
    onOpen: (url: string) => void;
    onDownload: () => Promise<void>;
  };
}

describe('PreviewPane PDF actions', () => {
  it('never exposes the previous PDF URL after the selected file changes', async () => {
    vi.mocked(filesApi.previewContent).mockResolvedValue({
      data: new Blob(['pdf'], { type: 'application/pdf' }),
    } as never);
    stubPreviewUrl('blob:pdf-a', 'blob:pdf-b');

    const { rerender } = render(<PreviewPane file={previewFile('pdf-a')} onClose={vi.fn()} />);

    await waitFor(() => {
      expect(pdfActionProps).toHaveBeenLastCalledWith(expect.objectContaining({ previewUrl: 'blob:pdf-a' }));
    });

    pdfActionProps.mockClear();
    await act(async () => {
      rerender(<PreviewPane file={previewFile('pdf-b')} onClose={vi.fn()} />);
    });

    expect(pdfActionProps.mock.calls[0]?.[0]).toEqual(expect.objectContaining({ previewUrl: null }));
  });

  it('does not render PDF actions for an image preview', async () => {
    vi.mocked(filesApi.previewContent).mockResolvedValue({
      data: new Blob(['image'], { type: 'image/png' }),
    } as never);
    stubPreviewUrl('blob:image');

    render(<PreviewPane file={previewFile('image-a', 'image/png')} onClose={vi.fn()} />);

    await waitFor(() => expect(filesApi.previewContent).toHaveBeenCalledWith('image-a'));
    expect(pdfActionProps).not.toHaveBeenCalled();
  });

  it('shows guidance when the browser blocks the PDF tab', async () => {
    vi.mocked(filesApi.previewContent).mockResolvedValue({
      data: new Blob(['pdf'], { type: 'application/pdf' }),
    } as never);
    openPdfInNewTabMock.mockReturnValue(false);
    stubPreviewUrl('blob:pdf-a');
    render(<PreviewPane file={previewFile('pdf-a')} onClose={vi.fn()} />);
    await waitFor(() => expect(latestPdfActionProps().previewUrl).toBe('blob:pdf-a'));

    latestPdfActionProps().onOpen('blob:pdf-a');

    expect(openPdfInNewTabMock).toHaveBeenCalledWith('blob:pdf-a');
    expect(toastErrorMock).toHaveBeenCalledWith(
      'Could not open a new tab. Allow pop-ups for DocuVault and try again.',
    );
  });

  it('downloads the authenticated Blob with the original filename', async () => {
    const downloadedBlob = new Blob(['download'], { type: 'application/pdf' });
    vi.mocked(filesApi.previewContent).mockResolvedValue({ data: downloadedBlob } as never);
    vi.mocked(filesApi.download).mockResolvedValue({ data: downloadedBlob } as never);
    stubPreviewUrl('blob:pdf-a');
    render(<PreviewPane file={previewFile('pdf-a')} onClose={vi.fn()} />);
    await waitFor(() => expect(latestPdfActionProps().previewUrl).toBe('blob:pdf-a'));

    await latestPdfActionProps().onDownload();

    expect(filesApi.download).toHaveBeenCalledWith('pdf-a');
    expect(downloadBlobMock).toHaveBeenCalledWith(downloadedBlob, 'pdf-a.pdf');
  });

  it('reports a failed authenticated download', async () => {
    vi.mocked(filesApi.previewContent).mockResolvedValue({
      data: new Blob(['pdf'], { type: 'application/pdf' }),
    } as never);
    vi.mocked(filesApi.download).mockRejectedValue(new Error('forbidden'));
    stubPreviewUrl('blob:pdf-a');
    render(<PreviewPane file={previewFile('pdf-a')} onClose={vi.fn()} />);
    await waitFor(() => expect(latestPdfActionProps().previewUrl).toBe('blob:pdf-a'));

    await latestPdfActionProps().onDownload();

    expect(toastErrorMock).toHaveBeenCalledWith(
      'PDF could not be downloaded. Check your access and try again.',
    );
  });
});
