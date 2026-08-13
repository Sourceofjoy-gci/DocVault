import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import toast from 'react-hot-toast';
import { useNavigate } from 'react-router-dom';
import { reportsApi } from '../api/client';
import { ESTATE_OFFICES } from '../constants/estateOffices';
import { useAuth } from '../context/AuthContext';
import { buildEstateReportInsights } from './estateReportInsights';
import type {
  EstateBeneficiaryRegisterReportRow,
  EstateDashboard,
  EstateDigitisationSummary,
  EstateDocumentIndexReportRow,
  EstateExceptionReportRow,
  EstateFileStatusReportRow,
  EstateOfficerProductivityReportRow,
  EstatePhysicalTrackingReportRow,
  EstateQualityCheckReportRow,
  EstateReportFilters,
  EstateReportListResponse,
  EstateScannedDocumentReportRow,
  EstateVerificationReportRow,
} from '../types';

type ReportKey =
  | 'fileStatus'
  | 'scannedDocuments'
  | 'documentIndex'
  | 'beneficiaryRegister'
  | 'qualityCheck'
  | 'verification'
  | 'productivity'
  | 'physicalTracking'
  | 'exceptions'
  | 'exportCentre';

type Column<T> = {
  key: string;
  header: string;
  render: (row: T) => string | number | boolean | null | undefined;
  tone?: (row: T) => string;
};

const REPORT_TABS: Array<{ key: ReportKey; label: string }> = [
  { key: 'fileStatus', label: 'File Register' },
  { key: 'scannedDocuments', label: 'Scan Register' },
  { key: 'documentIndex', label: 'Document Index' },
  { key: 'beneficiaryRegister', label: 'Beneficiary Register' },
  { key: 'qualityCheck', label: 'Quality Queue' },
  { key: 'verification', label: 'Verification Queue' },
  { key: 'productivity', label: 'Productivity' },
  { key: 'physicalTracking', label: 'Physical Tracking' },
  { key: 'exceptions', label: 'Exceptions' },
  { key: 'exportCentre', label: 'Exports' },
];

const initialFilters: EstateReportFilters & { date_from: string; date_to: string } = {
  q: '',
  region: '',
  assigned_officer: '',
  digitisation_status: '',
  verification_status: '',
  physical_file_location: '',
  scan_quality: '',
  missing_documents: false,
  duplicate_warnings: false,
  date_from: '',
  date_to: '',
};

function formatValue(value: string | number | boolean | null | undefined) {
  if (value === null || value === undefined || value === '') return '-';
  if (typeof value === 'boolean') return value ? 'Yes' : 'No';
  return String(value);
}

function formatNumber(value: number) {
  return value.toLocaleString();
}

function formatPercent(value: number) {
  return `${value}%`;
}

function toneForStatus(value: string) {
  const normalized = value.toLowerCase();
  if (normalized.includes('verified') || normalized.includes('complete') || normalized.includes('passed') || normalized.includes('good')) {
    return 'good';
  }
  if (normalized.includes('correction') || normalized.includes('poor') || normalized.includes('overdue') || normalized.includes('high')) {
    return 'danger';
  }
  if (normalized.includes('await') || normalized.includes('pending') || normalized.includes('medium') || normalized.includes('re-scan')) {
    return 'warn';
  }
  return 'neutral';
}

function statusChip(value: string | null | undefined) {
  const text = formatValue(value);
  return <span className={`estate-report-chip ${toneForStatus(text)}`}>{text}</span>;
}

function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

function getEstateFileId(row: unknown) {
  const record = row as { id?: string; estate_file_id?: string };
  return record.estate_file_id || record.id || null;
}

function ReportTable<T>({
  columns,
  rows,
  onOpenSummary,
}: {
  columns: Column<T>[];
  rows: T[];
  onOpenSummary?: (estateFileId: string) => void;
}) {
  if (!rows.length) {
    return <div className="estate-report-empty">No records found.</div>;
  }

  return (
    <div className="estate-report-table-wrap">
      <table className="estate-report-table">
        <thead>
          <tr>
            {columns.map((column) => (
              <th key={column.key}>{column.header}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => {
            const estateFileId = getEstateFileId(row);
            return (
              <tr
                key={`${estateFileId || 'row'}-${index}`}
                className={estateFileId && onOpenSummary ? 'clickable' : ''}
                onClick={() => estateFileId && onOpenSummary?.(estateFileId)}
              >
                {columns.map((column) => {
                  const rawValue = column.render(row);
                  const tone = column.tone?.(row);
                  return (
                    <td key={column.key}>
                      {tone ? (
                        <span className={`estate-report-chip ${tone}`}>{formatValue(rawValue)}</span>
                      ) : (
                        formatValue(rawValue)
                      )}
                    </td>
                  );
                })}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function SummaryMetric({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="estate-report-mini-metric">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function ExecutiveKpi({
  label,
  value,
  detail,
  tone,
  onClick,
}: {
  label: string;
  value: string | number;
  detail: string;
  tone: 'progress' | 'attention' | 'risk' | 'neutral';
  onClick?: () => void;
}) {
  const content = (
    <>
      <span>{label}</span>
      <strong>{value}</strong>
      <small>{detail}</small>
    </>
  );

  if (onClick) {
    return (
      <button type="button" className={`estate-executive-kpi ${tone}`} onClick={onClick}>
        {content}
      </button>
    );
  }

  return <div className={`estate-executive-kpi ${tone}`}>{content}</div>;
}

function ProgressRow({
  label,
  value,
  total,
  tone = 'progress',
}: {
  label: string;
  value: number;
  total: number;
  tone?: 'progress' | 'attention' | 'risk' | 'neutral';
}) {
  const ratio = total ? Math.round((value / total) * 100) : 0;

  return (
    <div className="estate-progress-row">
      <div>
        <span>{label}</span>
        <strong>{formatNumber(value)}</strong>
      </div>
      <div className="estate-progress-track" aria-hidden="true">
        <span className={tone} style={{ width: `${Math.min(ratio, 100)}%` }} />
      </div>
    </div>
  );
}

export default function EstateReports() {
  const { hasPermission } = useAuth();
  const navigate = useNavigate();
  const [activeTab, setActiveTab] = useState<ReportKey>('fileStatus');
  const [filters, setFilters] = useState(initialFilters);
  const [dashboard, setDashboard] = useState<EstateDashboard | null>(null);
  const [fileStatus, setFileStatus] = useState<EstateReportListResponse<EstateFileStatusReportRow>>({ items: [], total: 0 });
  const [scannedDocuments, setScannedDocuments] = useState<EstateReportListResponse<EstateScannedDocumentReportRow>>({ items: [], total: 0 });
  const [documentIndex, setDocumentIndex] = useState<EstateReportListResponse<EstateDocumentIndexReportRow>>({ items: [], total: 0 });
  const [beneficiaryRegister, setBeneficiaryRegister] = useState<EstateReportListResponse<EstateBeneficiaryRegisterReportRow>>({ items: [], total: 0 });
  const [qualityCheck, setQualityCheck] = useState<EstateReportListResponse<EstateQualityCheckReportRow>>({ items: [], total: 0 });
  const [verification, setVerification] = useState<EstateReportListResponse<EstateVerificationReportRow>>({ items: [], total: 0 });
  const [productivity, setProductivity] = useState<EstateReportListResponse<EstateOfficerProductivityReportRow>>({ items: [], total: 0 });
  const [physicalTracking, setPhysicalTracking] = useState<EstateReportListResponse<EstatePhysicalTrackingReportRow>>({ items: [], total: 0 });
  const [exceptions, setExceptions] = useState<EstateReportListResponse<EstateExceptionReportRow>>({ items: [], total: 0 });
  const [summary, setSummary] = useState<EstateDigitisationSummary | null>(null);
  const [loading, setLoading] = useState(false);
  const [summaryLoading, setSummaryLoading] = useState(false);
  const loadedReports = useRef(new Set<ReportKey>());
  const reportRequests = useRef(new Map<ReportKey, Promise<boolean>>());
  const reportRequestKeys = useRef(new Map<ReportKey, string>());
  const queuedFileStatusRefresh = useRef(false);
  const [fileStatusRefreshVersion, setFileStatusRefreshVersion] = useState(0);
  const dashboardLoaded = useRef(false);
  const dashboardRequest = useRef<Promise<boolean> | null>(null);
  const pendingLoads = useRef(0);

  const fileStatusParams = useMemo(() => ({
    q: filters.q || undefined,
    date_from: filters.date_from || undefined,
    date_to: filters.date_to || undefined,
    region: filters.region || undefined,
    assigned_officer: filters.assigned_officer || undefined,
    digitisation_status: filters.digitisation_status || undefined,
    verification_status: filters.verification_status || undefined,
    physical_file_location: filters.physical_file_location || undefined,
    scan_quality: filters.scan_quality || undefined,
    missing_documents: filters.missing_documents || undefined,
    duplicate_warnings: filters.duplicate_warnings || undefined,
  }), [filters]);

  const startLoading = useCallback(() => {
    pendingLoads.current += 1;
    setLoading(true);
  }, []);

  const finishLoading = useCallback(() => {
    pendingLoads.current = Math.max(0, pendingLoads.current - 1);
    if (pendingLoads.current === 0) setLoading(false);
  }, []);

  const loadDashboard = useCallback((force = false) => {
    if (!force && dashboardLoaded.current) return Promise.resolve(true);
    if (dashboardRequest.current) return dashboardRequest.current;

    startLoading();
    const request = (async () => {
      try {
        const response = await reportsApi.estateDashboard();
        setDashboard(response.data as EstateDashboard);
        dashboardLoaded.current = true;
        return true;
      } catch {
        toast.error('Estate digitisation dashboard could not be loaded');
        return false;
      } finally {
        dashboardRequest.current = null;
        finishLoading();
      }
    })();
    dashboardRequest.current = request;
    return request;
  }, [finishLoading, startLoading]);

  const loadReport = useCallback((report: ReportKey, force = false) => {
    if (report === 'exportCentre') return Promise.resolve(true);
    if (!force && loadedReports.current.has(report)) return Promise.resolve(true);
    const requestKey = report === 'fileStatus' ? JSON.stringify(fileStatusParams) : report;
    const activeRequest = reportRequests.current.get(report);
    if (activeRequest) {
      if (
        force
        && report === 'fileStatus'
        && reportRequestKeys.current.get(report) !== requestKey
      ) {
        queuedFileStatusRefresh.current = true;
      }
      return activeRequest;
    }

    startLoading();
    reportRequestKeys.current.set(report, requestKey);
    const request = (async () => {
      try {
        switch (report) {
          case 'fileStatus': {
            const response = await reportsApi.estateFileStatus(fileStatusParams);
            setFileStatus(response.data as EstateReportListResponse<EstateFileStatusReportRow>);
            break;
          }
          case 'scannedDocuments': {
            const response = await reportsApi.estateScannedDocuments();
            setScannedDocuments(response.data as EstateReportListResponse<EstateScannedDocumentReportRow>);
            break;
          }
          case 'documentIndex': {
            const response = await reportsApi.estateDocumentIndex();
            setDocumentIndex(response.data as EstateReportListResponse<EstateDocumentIndexReportRow>);
            break;
          }
          case 'beneficiaryRegister': {
            const response = await reportsApi.estateBeneficiaryRegister();
            setBeneficiaryRegister(response.data as EstateReportListResponse<EstateBeneficiaryRegisterReportRow>);
            break;
          }
          case 'qualityCheck': {
            const response = await reportsApi.estateQualityCheck();
            setQualityCheck(response.data as EstateReportListResponse<EstateQualityCheckReportRow>);
            break;
          }
          case 'verification': {
            const response = await reportsApi.estateVerification();
            setVerification(response.data as EstateReportListResponse<EstateVerificationReportRow>);
            break;
          }
          case 'productivity': {
            const response = await reportsApi.estateOfficerProductivity();
            setProductivity(response.data as EstateReportListResponse<EstateOfficerProductivityReportRow>);
            break;
          }
          case 'physicalTracking': {
            const response = await reportsApi.estatePhysicalTracking();
            setPhysicalTracking(response.data as EstateReportListResponse<EstatePhysicalTrackingReportRow>);
            break;
          }
          case 'exceptions': {
            const response = await reportsApi.estateExceptions();
            setExceptions(response.data as EstateReportListResponse<EstateExceptionReportRow>);
            break;
          }
        }
        loadedReports.current.add(report);
        return true;
      } catch {
        toast.error('Estate digitisation report could not be loaded');
        return false;
      } finally {
        reportRequests.current.delete(report);
        reportRequestKeys.current.delete(report);
        finishLoading();
        if (report === 'fileStatus' && queuedFileStatusRefresh.current) {
          queuedFileStatusRefresh.current = false;
          setFileStatusRefreshVersion((version) => version + 1);
        }
      }
    })();
    reportRequests.current.set(report, request);
    return request;
  }, [fileStatusParams, finishLoading, startLoading]);

  const loadReports = useCallback(async () => {
    await Promise.all([loadDashboard(true), loadReport(activeTab, true)]);
  }, [activeTab, loadDashboard, loadReport]);

  useEffect(() => {
    void loadDashboard();
  }, [loadDashboard]);

  useEffect(() => {
    void loadReport(activeTab);
  }, [activeTab, loadReport]);

  useEffect(() => {
    void loadReport('fileStatus', true);
  }, [fileStatusParams, fileStatusRefreshVersion, loadReport]);

  const openSummary = async (estateFileId: string) => {
    setSummaryLoading(true);
    try {
      const response = await reportsApi.estateDigitisationSummary(estateFileId);
      setSummary(response.data as EstateDigitisationSummary);
    } catch {
      toast.error('File summary could not be loaded');
    } finally {
      setSummaryLoading(false);
    }
  };

  const exportStatus = async () => {
    if (!hasPermission('reports.export')) {
      toast.error('You do not have permission to perform this action');
      return;
    }
    try {
      const response = await reportsApi.estateExportCsv('file-status');
      downloadBlob(response.data, 'estate-file-status-report.csv');
    } catch {
      toast.error('Estate report could not be exported');
    }
  };

  const generatedAt = useMemo(
    () => new Intl.DateTimeFormat('en-ZA', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date()),
    []
  );

  const insights = useMemo(() => dashboard ? buildEstateReportInsights(dashboard) : null, [dashboard]);

  const activeFilterCount = useMemo(() => Object.entries(filters).filter(([, value]) => Boolean(value)).length, [filters]);
  const scopeLabel = filters.region
    ? ESTATE_OFFICES.find((office) => office.value === filters.region)?.label || filters.region
    : 'All offices';
  const activeFilterLabel = activeFilterCount
    ? `${activeFilterCount} filter${activeFilterCount === 1 ? '' : 's'} applied`
    : 'All records';

  const tabTotals: Record<ReportKey, number | null> = {
    fileStatus: fileStatus.total,
    scannedDocuments: scannedDocuments.total,
    documentIndex: documentIndex.total,
    beneficiaryRegister: beneficiaryRegister.total,
    qualityCheck: qualityCheck.total,
    verification: verification.total,
    productivity: productivity.total,
    physicalTracking: physicalTracking.total,
    exceptions: exceptions.total,
    exportCentre: null,
  };

  const activeTabTotal = tabTotals[activeTab];
  const canEditEstateCapture = hasPermission('file.edit.draft') || hasPermission('file.edit.returned');

  const resetFilters = () => {
    setFilters({ ...initialFilters });
  };

  const fileColumns: Column<EstateFileStatusReportRow>[] = [
    { key: 'estate_file_no', header: 'Estate File No.', render: (row) => row.estate_file_no },
    { key: 'masters_number', header: "Master's No.", render: (row) => row.masters_number },
    { key: 'estate_of_late', header: 'Estate of the Late', render: (row) => row.estate_of_late },
    { key: 'location', header: 'Physical Location', render: (row) => row.physical_file_location },
    { key: 'officer', header: 'Assigned Officer', render: (row) => row.assigned_officer },
    { key: 'capture_status', header: 'Capture Status', render: (row) => row.capture_status, tone: (row) => toneForStatus(row.capture_status) },
    { key: 'verification_status', header: 'Verification', render: (row) => row.verification_status, tone: (row) => toneForStatus(row.verification_status) },
    { key: 'documents', header: 'Docs', render: (row) => row.documents_uploaded },
    { key: 'scan_quality', header: 'Scan Quality', render: (row) => row.scan_quality, tone: (row) => toneForStatus(row.scan_quality) },
    { key: 'action', header: 'Action Required', render: (row) => row.action_required },
  ];

  const scannedColumns: Column<EstateScannedDocumentReportRow>[] = [
    { key: 'estate_file_no', header: 'Estate File No.', render: (row) => row.estate_file_no },
    { key: 'masters_number', header: "Master's No.", render: (row) => row.masters_number },
    { key: 'document_type', header: 'Document Type', render: (row) => row.document_type },
    { key: 'folio_no', header: 'Folio No.', render: (row) => row.folio_no },
    { key: 'file_name', header: 'File Name', render: (row) => row.file_name },
    { key: 'scan_date', header: 'Scan Date', render: (row) => row.scan_date },
    { key: 'scanned_by', header: 'Scanned By', render: (row) => row.scanned_by },
    { key: 'scan_quality', header: 'Scan Quality', render: (row) => row.scan_quality, tone: (row) => toneForStatus(row.scan_quality) },
    { key: 'rescan_required', header: 'Re-scan', render: (row) => row.rescan_required, tone: (row) => row.rescan_required ? 'danger' : 'good' },
    { key: 'remarks', header: 'Remarks', render: (row) => row.remarks },
  ];

  const indexColumns: Column<EstateDocumentIndexReportRow>[] = [
    { key: 'estate_file_no', header: 'Estate File No.', render: (row) => row.estate_file_no },
    { key: 'masters_number', header: "Master's No.", render: (row) => row.masters_number },
    { key: 'folio_count', header: 'Folio Entries', render: (row) => row.number_of_folio_entries_captured },
    { key: 'missing_scans', header: 'Missing Scans', render: (row) => row.folio_numbers_missing_scanned_documents.length },
    { key: 'missing_folio', header: 'Scans Missing Folio', render: (row) => row.scanned_documents_missing_folio_numbers.length },
    { key: 'descriptions', header: 'Descriptions', render: (row) => row.document_descriptions_captured, tone: (row) => toneForStatus(row.document_descriptions_captured) },
    { key: 'signature', header: 'Signature and Date', render: (row) => row.signature_and_date_captured, tone: (row) => toneForStatus(row.signature_and_date_captured) },
    { key: 'unclear', header: 'Unclear', render: (row) => row.unclear_entries },
  ];

  const beneficiaryColumns: Column<EstateBeneficiaryRegisterReportRow>[] = [
    { key: 'estate_file_no', header: 'Estate File No.', render: (row) => row.estate_file_no },
    { key: 'estate_of_late', header: 'Estate of the Late', render: (row) => row.estate_of_late },
    { key: 'entries', header: 'Entries', render: (row) => row.beneficiary_entries_captured },
    { key: 'names', header: 'Names Captured', render: (row) => row.beneficiary_names_captured, tone: (row) => toneForStatus(row.beneficiary_names_captured) },
    { key: 'book_no', header: 'Book No.', render: (row) => row.book_no },
    { key: 'folio_no', header: 'Folio No.', render: (row) => row.folio_no },
    { key: 'balance', header: 'Balance to Date', render: (row) => row.balance_to_date },
    { key: 'incomplete', header: 'Incomplete Rows', render: (row) => row.rows_with_incomplete_data, tone: (row) => row.rows_with_incomplete_data ? 'warn' : 'good' },
    { key: 'remarks', header: 'Remarks', render: (row) => row.remarks_for_unclear_handwriting },
  ];

  const qualityColumns: Column<EstateQualityCheckReportRow>[] = [
    { key: 'estate_file_no', header: 'Estate File No.', render: (row) => row.estate_file_no },
    { key: 'masters_number', header: "Master's No.", render: (row) => row.masters_number },
    { key: 'estate_of_late', header: 'Estate of the Late', render: (row) => row.estate_of_late },
    { key: 'status', header: 'QC Status', render: (row) => row.quality_check_status, tone: (row) => toneForStatus(row.quality_check_status) },
    { key: 'checked_by', header: 'Checked By', render: (row) => row.checked_by },
    { key: 'check_date', header: 'Check Date', render: (row) => row.check_date },
    { key: 'missing', header: 'Missing Fields', render: (row) => row.missing_mandatory_fields, tone: (row) => row.missing_mandatory_fields ? 'warn' : 'good' },
    { key: 'scan', header: 'Scan Result', render: (row) => row.scan_quality_result, tone: (row) => toneForStatus(row.scan_quality_result) },
    { key: 'action', header: 'Action Required', render: (row) => row.action_required },
  ];

  const verificationColumns: Column<EstateVerificationReportRow>[] = [
    { key: 'estate_file_no', header: 'Estate File No.', render: (row) => row.estate_file_no },
    { key: 'masters_number', header: "Master's No.", render: (row) => row.masters_number },
    { key: 'estate_of_late', header: 'Estate of the Late', render: (row) => row.estate_of_late },
    { key: 'status', header: 'Verification', render: (row) => row.verification_status, tone: (row) => toneForStatus(row.verification_status) },
    { key: 'sent', header: 'Sent Date', render: (row) => row.sent_for_verification_date },
    { key: 'verified_by', header: 'Verified By', render: (row) => row.verified_by },
    { key: 'verified_date', header: 'Verified Date', render: (row) => row.verification_date },
    { key: 'correction', header: 'Correction Status', render: (row) => row.correction_status, tone: (row) => toneForStatus(row.correction_status) },
    { key: 'action', header: 'Action Required', render: (row) => row.action_required },
  ];

  const productivityColumns: Column<EstateOfficerProductivityReportRow>[] = [
    { key: 'name', header: 'Officer', render: (row) => row.officer_name },
    { key: 'role', header: 'Role', render: (row) => row.role },
    { key: 'office', header: 'Office', render: (row) => row.office_or_region },
    { key: 'captured', header: 'Files Captured', render: (row) => row.files_captured },
    { key: 'scanned', header: 'Documents Scanned', render: (row) => row.files_scanned },
    { key: 'verified', header: 'Files Verified', render: (row) => row.files_verified },
    { key: 'corrections', header: 'Returned', render: (row) => row.files_returned_for_correction, tone: (row) => row.files_returned_for_correction ? 'warn' : 'good' },
    { key: 'outstanding', header: 'Outstanding', render: (row) => row.outstanding_assigned_files },
    { key: 'rework', header: 'Rework Rate', render: (row) => `${row.rework_rate}%`, tone: (row) => row.rework_rate > 0 ? 'warn' : 'good' },
  ];

  const trackingColumns: Column<EstatePhysicalTrackingReportRow>[] = [
    { key: 'estate_file_no', header: 'Estate File No.', render: (row) => row.estate_file_no },
    { key: 'masters_number', header: "Master's No.", render: (row) => row.masters_number },
    { key: 'estate_of_late', header: 'Estate of the Late', render: (row) => row.estate_of_late },
    { key: 'location', header: 'Location', render: (row) => row.physical_file_location },
    { key: 'box', header: 'Box', render: (row) => row.box_number },
    { key: 'shelf', header: 'Shelf', render: (row) => row.shelf_number },
    { key: 'registry', header: 'Registry Room', render: (row) => row.registry_room },
    { key: 'movement', header: 'Movement Status', render: (row) => row.file_movement_status, tone: (row) => toneForStatus(row.file_movement_status) },
    { key: 'officer', header: 'Current Officer', render: (row) => row.officer_currently_handling_file },
    { key: 'status', header: 'Digitisation', render: (row) => row.digitisation_status },
  ];

  const exceptionColumns: Column<EstateExceptionReportRow>[] = [
    { key: 'type', header: 'Exception Type', render: (row) => row.exception_type },
    { key: 'severity', header: 'Severity', render: (row) => row.severity, tone: (row) => toneForStatus(row.severity) },
    { key: 'estate_file_no', header: 'Estate File No.', render: (row) => row.estate_file_no },
    { key: 'masters_number', header: "Master's No.", render: (row) => row.masters_number },
    { key: 'estate_of_late', header: 'Estate of the Late', render: (row) => row.estate_of_late },
    { key: 'officer', header: 'Assigned Officer', render: (row) => row.assigned_officer },
    { key: 'days', header: 'Days Open', render: (row) => row.days_open, tone: (row) => row.days_open > 3 ? 'danger' : 'neutral' },
    { key: 'action', header: 'Action Required', render: (row) => row.action_required },
  ];

  return (
    <div className="estate-reporting">
      <section className="estate-report-header">
        <div className="estate-executive-title">
          <span className="estate-report-kicker">Executive estate digitisation report</span>
          <h1>Estate File Digitisation Command Report</h1>
          <p>Master of the High Court soft-copy conversion monitoring for executive decision-making.</p>
          <div className="estate-report-meta">
            <span>Generated {generatedAt}</span>
            <span>{scopeLabel}</span>
            <span>{activeFilterLabel}</span>
          </div>
        </div>
        <div className="estate-report-actions">
          <button type="button" className="estate-report-secondary" onClick={() => void loadReports()} disabled={loading}>
            Refresh
          </button>
          <button type="button" className="estate-report-secondary" onClick={() => window.print()}>
            Print
          </button>
          <button type="button" className="estate-report-secondary" onClick={() => window.print()}>
            PDF
          </button>
          <button type="button" className="estate-report-primary" onClick={() => void exportStatus()} disabled={!hasPermission('reports.export')}>
            Export Excel
          </button>
        </div>
      </section>

      {dashboard && insights && (
        <>
          <section className="estate-executive-summary">
            <div className="estate-executive-narrative">
              <span className="estate-section-label">Executive summary</span>
              <h2>{formatPercent(insights.completionRate)} complete across {formatNumber(insights.totalFiles)} registered estate files</h2>
              <div className="estate-summary-lines">
                {insights.summaryLines.map((line) => (
                  <p key={line}>{line}</p>
                ))}
              </div>
            </div>
            <aside className="estate-executive-priorities" aria-label="Executive priorities">
              <span className="estate-section-label">Management priorities</span>
              <h2>Next decisions</h2>
              <ol>
                {insights.priorities.map((priority) => (
                  <li key={priority.title} className={priority.tone}>
                    <strong>{priority.title}</strong>
                    <span>{priority.detail}</span>
                  </li>
                ))}
              </ol>
            </aside>
          </section>

          <section className="estate-executive-kpis" aria-label="Executive KPIs">
            <ExecutiveKpi
              label="Total estate files"
              value={formatNumber(dashboard.cards.total_files_registered)}
              detail="Registered in current scope"
              tone="neutral"
            />
            <ExecutiveKpi
              label="Completion"
              value={formatPercent(insights.completionRate)}
              detail={`${formatNumber(dashboard.cards.files_completed)} files complete`}
              tone="progress"
            />
            <ExecutiveKpi
              label="Verified"
              value={formatPercent(insights.verificationRate)}
              detail={`${formatNumber(dashboard.cards.files_verified)} files accepted`}
              tone="progress"
              onClick={() => {
                setActiveTab('fileStatus');
                setFilters((current) => ({ ...current, verification_status: 'Verified' }));
              }}
            />
            <ExecutiveKpi
              label="Risk indicators"
              value={formatNumber(insights.riskIndicators)}
              detail="Correction, metadata, quality, and duplicate signals"
              tone={insights.riskIndicators ? 'risk' : 'progress'}
            />
            <ExecutiveKpi
              label="Needs correction"
              value={formatNumber(dashboard.cards.files_requiring_correction)}
              detail="Returned before completion"
              tone={dashboard.cards.files_requiring_correction ? 'attention' : 'progress'}
              onClick={() => {
                setActiveTab('fileStatus');
                setFilters((current) => ({ ...current, digitisation_status: 'needs_correction' }));
              }}
            />
            <ExecutiveKpi
              label="Poor scan quality"
              value={formatNumber(dashboard.cards.files_with_poor_scan_quality)}
              detail="Potential rescan exposure"
              tone={dashboard.cards.files_with_poor_scan_quality ? 'risk' : 'progress'}
              onClick={() => {
                setActiveTab('fileStatus');
                setFilters((current) => ({ ...current, scan_quality: 'Poor' }));
              }}
            />
            <ExecutiveKpi
              label="Missing metadata"
              value={formatNumber(dashboard.cards.files_with_missing_key_metadata)}
              detail="Search and audit readiness gap"
              tone={dashboard.cards.files_with_missing_key_metadata ? 'risk' : 'progress'}
            />
            <ExecutiveKpi
              label="Duplicate warnings"
              value={formatNumber(dashboard.cards.files_with_duplicate_file_number_warnings)}
              detail="Registry validation required"
              tone={dashboard.cards.files_with_duplicate_file_number_warnings ? 'attention' : 'progress'}
              onClick={() => {
                setActiveTab('fileStatus');
                setFilters((current) => ({ ...current, duplicate_warnings: true }));
              }}
            />
          </section>

          <section className="estate-executive-grid" aria-label="Report analysis">
            <div className="estate-report-block">
              <span className="estate-section-label">Progress funnel</span>
              <h2>Digitisation movement</h2>
              <ProgressRow label="Not started" value={dashboard.cards.files_not_yet_started} total={dashboard.cards.total_files_registered} tone="neutral" />
              <ProgressRow label="In capture" value={dashboard.cards.files_currently_being_captured} total={dashboard.cards.total_files_registered} tone="attention" />
              <ProgressRow label="Awaiting quality control" value={dashboard.cards.files_awaiting_quality_check} total={dashboard.cards.total_files_registered} tone="attention" />
              <ProgressRow label="Sent for verification" value={dashboard.cards.files_sent_for_verification} total={dashboard.cards.total_files_registered} tone="progress" />
              <ProgressRow label="Verified" value={dashboard.cards.files_verified} total={dashboard.cards.total_files_registered} tone="progress" />
              <ProgressRow label="Completed" value={dashboard.cards.files_completed} total={dashboard.cards.total_files_registered} tone="progress" />
            </div>
            <div className="estate-report-block">
              <span className="estate-section-label">Risk and exceptions</span>
              <h2>Management exposure</h2>
              <ProgressRow label="Needs correction" value={dashboard.cards.files_requiring_correction} total={dashboard.cards.total_files_registered} tone="attention" />
              <ProgressRow label="Missing key metadata" value={dashboard.cards.files_with_missing_key_metadata} total={dashboard.cards.total_files_registered} tone="risk" />
              <ProgressRow label="Poor scan quality" value={dashboard.cards.files_with_poor_scan_quality} total={dashboard.cards.total_files_registered} tone="risk" />
              <ProgressRow label="Duplicate warnings" value={dashboard.cards.files_with_duplicate_file_number_warnings} total={dashboard.cards.total_files_registered} tone="attention" />
              <div className="estate-distribution-list">
                {dashboard.scan_quality.map((item) => (
                  <SummaryMetric key={item.quality} label={`Scan quality: ${item.quality}`} value={formatNumber(item.count)} />
                ))}
              </div>
            </div>
            <div className="estate-report-block">
              <span className="estate-section-label">Operational throughput</span>
              <h2>Supervisor view</h2>
              <SummaryMetric label="Files completed this period" value={formatNumber(dashboard.supervisor_metrics.files_completed_this_period)} />
              <SummaryMetric label="Verification overdue" value={formatNumber(dashboard.supervisor_metrics.verification_overdue)} />
              <SummaryMetric label="Avg files captured per day" value={dashboard.supervisor_metrics.average_files_captured_per_day} />
              <SummaryMetric label="Avg documents scanned per day" value={dashboard.supervisor_metrics.average_documents_scanned_per_day} />
              <SummaryMetric label="Correction rate" value={`${dashboard.supervisor_metrics.correction_rate}%`} />
              <SummaryMetric label="Rescan rate" value={`${dashboard.supervisor_metrics.rescan_rate}%`} />
            </div>
          </section>
        </>
      )}

      <details className="estate-report-filter-shell">
        <summary>
          <span>
            <small>Filters and scope</small>
            <strong>Adjust report controls</strong>
          </span>
          <em>{activeFilterLabel}</em>
        </summary>
        <section className="estate-report-filter-bar" aria-label="Report filters">
          <label>
            <span>Search</span>
            <input value={filters.q || ''} onChange={(event) => setFilters((current) => ({ ...current, q: event.target.value }))} placeholder="File no., Master's no., estate name" />
          </label>
          <label>
            <span>Date From</span>
            <input type="date" value={filters.date_from} onChange={(event) => setFilters((current) => ({ ...current, date_from: event.target.value }))} />
          </label>
          <label>
            <span>Date To</span>
            <input type="date" value={filters.date_to} onChange={(event) => setFilters((current) => ({ ...current, date_to: event.target.value }))} />
          </label>
          <label>
            <span>Region / Office</span>
            <select value={filters.region || ''} onChange={(event) => setFilters((current) => ({ ...current, region: event.target.value }))}>
              <option value="">All offices</option>
              {ESTATE_OFFICES.map((office) => (
                <option key={office.value} value={office.value}>
                  {office.label}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span>Officer</span>
            <input value={filters.assigned_officer || ''} onChange={(event) => setFilters((current) => ({ ...current, assigned_officer: event.target.value }))} />
          </label>
          <label>
            <span>Status</span>
            <select value={filters.digitisation_status || ''} onChange={(event) => setFilters((current) => ({ ...current, digitisation_status: event.target.value }))}>
              <option value="">All</option>
              <option value="draft">In Capture</option>
              <option value="captured">Sent for Verification</option>
              <option value="verified">Verified</option>
              <option value="needs_correction">Needs Correction</option>
            </select>
          </label>
          <label>
            <span>Verification</span>
            <select value={filters.verification_status || ''} onChange={(event) => setFilters((current) => ({ ...current, verification_status: event.target.value }))}>
              <option value="">All</option>
              <option value="Not Sent">Not Sent</option>
              <option value="Awaiting">Awaiting</option>
              <option value="Verified">Verified</option>
              <option value="Returned">Returned</option>
            </select>
          </label>
          <label>
            <span>Scan Quality</span>
            <select value={filters.scan_quality || ''} onChange={(event) => setFilters((current) => ({ ...current, scan_quality: event.target.value }))}>
              <option value="">All</option>
              <option value="Good">Good</option>
              <option value="Acceptable">Acceptable</option>
              <option value="Poor">Poor</option>
              <option value="Re-scan Required">Re-scan Required</option>
            </select>
          </label>
          <label className="estate-report-check">
            <input type="checkbox" checked={!!filters.missing_documents} onChange={(event) => setFilters((current) => ({ ...current, missing_documents: event.target.checked }))} />
            <span>Missing documents</span>
          </label>
          <label className="estate-report-check">
            <input type="checkbox" checked={!!filters.duplicate_warnings} onChange={(event) => setFilters((current) => ({ ...current, duplicate_warnings: event.target.checked }))} />
            <span>Duplicates</span>
          </label>
          <button type="button" className="estate-report-secondary estate-filter-reset" onClick={resetFilters}>
            Reset filters
          </button>
        </section>
      </details>

      <section className="estate-report-detail-heading">
        <div>
          <span className="estate-section-label">Operational drill-down</span>
          <h2>{REPORT_TABS.find((tab) => tab.key === activeTab)?.label}</h2>
          <p>Detailed registers remain available for audit, supervisor review, and exception follow-up.</p>
        </div>
        {activeTabTotal !== null && (
          <strong>{formatNumber(activeTabTotal)} records</strong>
        )}
      </section>

      <nav className="estate-report-tabs" aria-label="Estate report tabs">
        {REPORT_TABS.map((tab) => (
          <button key={tab.key} type="button" className={activeTab === tab.key ? 'active' : ''} onClick={() => setActiveTab(tab.key)}>
            {tab.label}
          </button>
        ))}
      </nav>

      <section className="estate-report-panel">
        {loading ? (
          <div className="estate-report-empty">Loading reports...</div>
        ) : (
          <>
            {activeTab === 'fileStatus' && <ReportTable columns={fileColumns} rows={fileStatus.items} onOpenSummary={openSummary} />}
            {activeTab === 'scannedDocuments' && <ReportTable columns={scannedColumns} rows={scannedDocuments.items} onOpenSummary={openSummary} />}
            {activeTab === 'documentIndex' && <ReportTable columns={indexColumns} rows={documentIndex.items} onOpenSummary={openSummary} />}
            {activeTab === 'beneficiaryRegister' && <ReportTable columns={beneficiaryColumns} rows={beneficiaryRegister.items} onOpenSummary={openSummary} />}
            {activeTab === 'qualityCheck' && <ReportTable columns={qualityColumns} rows={qualityCheck.items} onOpenSummary={openSummary} />}
            {activeTab === 'verification' && <ReportTable columns={verificationColumns} rows={verification.items} onOpenSummary={openSummary} />}
            {activeTab === 'productivity' && <ReportTable columns={productivityColumns} rows={productivity.items} />}
            {activeTab === 'physicalTracking' && <ReportTable columns={trackingColumns} rows={physicalTracking.items} onOpenSummary={openSummary} />}
            {activeTab === 'exceptions' && <ReportTable columns={exceptionColumns} rows={exceptions.items} onOpenSummary={openSummary} />}
            {activeTab === 'exportCentre' && (
              <div className="estate-export-centre">
                <div>
                  <h2>Report Exports</h2>
                  <p>Daily, weekly, monthly, and quarterly outputs use the current authorized estate report data.</p>
                </div>
                <div className="estate-export-grid">
                  {['Daily Report', 'Weekly Report', 'Monthly Report', 'Quarterly Report', 'Filtered Data', 'File-Level Summary'].map((label) => (
                    <button key={label} type="button" className="estate-report-secondary" disabled={label === 'Filtered Data' && !hasPermission('reports.export')} onClick={() => label === 'Filtered Data' ? void exportStatus() : window.print()}>
                      {label}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </>
        )}
      </section>

      {(summary || summaryLoading) && (
        <aside className="estate-summary-drawer" aria-label="File-level digitisation summary">
          <div className="estate-summary-drawer-header">
            <h2>File Summary</h2>
            <div className="estate-summary-drawer-actions">
              {summary && canEditEstateCapture && (
                <button type="button" onClick={() => navigate(`/estate-capture/${summary.file.id}`)}>
                  Edit Capture
                </button>
              )}
              <button type="button" onClick={() => setSummary(null)}>Close</button>
            </div>
          </div>
          {summaryLoading ? (
            <div className="estate-report-empty">Loading summary...</div>
          ) : summary ? (
            <div className="estate-summary-drawer-body">
              <div className="estate-summary-title">
                <strong>{summary.file.estate_file_no}</strong>
                {statusChip(summary.file.capture_status)}
              </div>
              <SummaryMetric label="Master's Number" value={summary.file.masters_number || '-'} />
              <SummaryMetric label="Estate of the Late" value={summary.file.estate_of_late} />
              <SummaryMetric label="Physical Location" value={summary.file.physical_file_location || '-'} />
              <SummaryMetric label="Documents Uploaded" value={summary.file.documents_uploaded} />
              <SummaryMetric label="Scan Quality" value={summary.file.scan_quality} />
              <SummaryMetric label="Action Required" value={summary.file.action_required} />
              <div>
                <h3>Exceptions</h3>
                {summary.exceptions.length ? (
                  summary.exceptions.map((item) => (
                    <div key={`${item.exception_type}-${item.detected_date}`} className="estate-summary-exception">
                      <span>{item.exception_type}</span>
                      <strong>{item.severity}</strong>
                    </div>
                  ))
                ) : (
                  <p className="estate-report-muted">No open exceptions.</p>
                )}
              </div>
              <div>
                <h3>Activity</h3>
                {summary.activity_timeline.slice(0, 6).map((item) => (
                  <div key={item.id} className="estate-summary-activity">
                    <span>{item.action}</span>
                    <small>{new Date(item.created_at).toLocaleString()}</small>
                  </div>
                ))}
              </div>
            </div>
          ) : null}
        </aside>
      )}
    </div>
  );
}
