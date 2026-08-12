import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import EstateReports from './EstateReports';

const reportApiMocks = vi.hoisted(() => ({
  estateDashboard: vi.fn(),
  estateFileStatus: vi.fn(),
  estateScannedDocuments: vi.fn(),
  estateDocumentIndex: vi.fn(),
  estateBeneficiaryRegister: vi.fn(),
  estateQualityCheck: vi.fn(),
  estateVerification: vi.fn(),
  estateOfficerProductivity: vi.fn(),
  estatePhysicalTracking: vi.fn(),
  estateExceptions: vi.fn(),
  estateDigitisationSummary: vi.fn(),
  estateExportCsv: vi.fn(),
}));

vi.mock('../api/client', () => ({ reportsApi: reportApiMocks }));
vi.mock('../context/AuthContext', () => ({
  useAuth: () => ({ hasPermission: () => true }),
}));

const emptyReport = { data: { items: [], total: 0 } };

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((next) => {
    resolve = next;
  });
  return { promise, resolve };
}

function renderReports() {
  return render(
    <MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <EstateReports />
    </MemoryRouter>,
  );
}

describe('EstateReports request loading', () => {
  beforeEach(() => {
    for (const mock of Object.values(reportApiMocks)) {
      mock.mockReset();
      mock.mockResolvedValue(emptyReport);
    }
    reportApiMocks.estateDashboard.mockResolvedValue({ data: null });
  });

  it('loads only the dashboard and visible File Register on entry', async () => {
    renderReports();

    await waitFor(() => {
      expect(reportApiMocks.estateDashboard).toHaveBeenCalledTimes(1);
      expect(reportApiMocks.estateFileStatus).toHaveBeenCalledTimes(1);
    });

    expect(reportApiMocks.estateScannedDocuments).not.toHaveBeenCalled();
    expect(reportApiMocks.estateDocumentIndex).not.toHaveBeenCalled();
    expect(reportApiMocks.estateBeneficiaryRegister).not.toHaveBeenCalled();
    expect(reportApiMocks.estateQualityCheck).not.toHaveBeenCalled();
    expect(reportApiMocks.estateVerification).not.toHaveBeenCalled();
    expect(reportApiMocks.estateOfficerProductivity).not.toHaveBeenCalled();
    expect(reportApiMocks.estatePhysicalTracking).not.toHaveBeenCalled();
    expect(reportApiMocks.estateExceptions).not.toHaveBeenCalled();
  });

  it('loads a detail tab once and caches its successful response', async () => {
    renderReports();
    await waitFor(() => expect(reportApiMocks.estateFileStatus).toHaveBeenCalledTimes(1));
    expect(reportApiMocks.estateExceptions).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole('button', { name: 'Exceptions' }));
    await waitFor(() => expect(reportApiMocks.estateExceptions).toHaveBeenCalledTimes(1));

    fireEvent.click(screen.getByRole('button', { name: 'File Register' }));
    fireEvent.click(screen.getByRole('button', { name: 'Exceptions' }));
    await waitFor(() => expect(reportApiMocks.estateExceptions).toHaveBeenCalledTimes(1));
  });

  it('refreshes the dashboard and active report', async () => {
    renderReports();
    await waitFor(() => expect(reportApiMocks.estateFileStatus).toHaveBeenCalledTimes(1));
    expect(reportApiMocks.estateExceptions).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Exceptions' }));
    await waitFor(() => expect(reportApiMocks.estateExceptions).toHaveBeenCalledTimes(1));

    fireEvent.click(screen.getByRole('button', { name: 'Refresh' }));

    await waitFor(() => {
      expect(reportApiMocks.estateDashboard).toHaveBeenCalledTimes(2);
      expect(reportApiMocks.estateExceptions).toHaveBeenCalledTimes(2);
    });
    expect(reportApiMocks.estateFileStatus).toHaveBeenCalledTimes(1);
  });

  it('loads the latest File Register filters after an older request settles', async () => {
    const firstRequest = deferred<typeof emptyReport>();
    reportApiMocks.estateFileStatus
      .mockReturnValueOnce(firstRequest.promise)
      .mockResolvedValue(emptyReport);
    renderReports();
    await waitFor(() => expect(reportApiMocks.estateFileStatus).toHaveBeenCalledTimes(1));

    fireEvent.change(screen.getByPlaceholderText("File no., Master's no., estate name"), {
      target: { value: 'latest filters' },
    });
    firstRequest.resolve(emptyReport);

    await waitFor(() => expect(reportApiMocks.estateFileStatus).toHaveBeenCalledTimes(2));
    expect(reportApiMocks.estateFileStatus).toHaveBeenLastCalledWith(
      expect.objectContaining({ q: 'latest filters' }),
    );
  });
});
