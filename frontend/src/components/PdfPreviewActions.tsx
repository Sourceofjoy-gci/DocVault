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
    <div className="docuvault-pdf-actions" role="toolbar" aria-label="PDF actions">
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
        aria-label={isDownloading ? 'Downloading PDF' : 'Download PDF'}
        aria-busy={isDownloading}
        title="Download PDF"
      >
        <Download size={15} aria-hidden="true" />
        <span>{isDownloading ? 'Downloading...' : 'Download'}</span>
      </button>
    </div>
  );
}
