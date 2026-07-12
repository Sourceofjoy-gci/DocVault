import { useEffect, useMemo, useRef, useState } from 'react';
import type { ChangeEvent, Dispatch, SetStateAction } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import toast from 'react-hot-toast';
import { estateFilesApi } from '../api/client';
import { ESTATE_OFFICE_SELECT_OPTIONS } from '../constants/estateOffices';
import { useAuth } from '../context/AuthContext';
import { useUpload, useWorkspaces } from '../hooks/useFiles';
import type { EstateFileRecord } from '../types';

type SectionValues = Record<string, string>;
type EstateStatus = 'draft' | 'captured' | 'submitted_quality_check' | 'reviewed' | 'verified' | 'needs_correction' | 'returned_for_correction';
type ScanUploadStatus = 'pending' | 'uploading' | 'complete' | 'failed';
type ExistingScanAttachment = Record<string, unknown>;

type FieldConfig = {
  key: string;
  label: string;
  type?: 'text' | 'date' | 'number' | 'select' | 'textarea';
  required?: boolean;
  options?: Array<{ value: string; label: string }>;
  placeholder?: string;
};

type BeneficiaryRow = {
  id: string;
  date: string;
  name_of_beneficiary: string;
  book_no: string;
  folio_no: string;
  balance_to_date: string;
  remarks: string;
};

type DocumentIndexRow = {
  id: string;
  folio_no: string;
  description_of_document: string;
  signature_and_date: string;
  linked_scanned_document: string;
  document_category: string;
  remarks: string;
};

type ScanAttachment = {
  id: string;
  file: File;
  scan_type: string;
  original_page_number: string;
  folio_no: string;
  document_description: string;
  scan_date: string;
  scan_quality: string;
  remarks: string;
  status: ScanUploadStatus;
  progress: number;
  error: string | null;
};

const TABS = [
  { id: 'identification', label: 'File Identification' },
  { id: 'preliminary', label: 'Preliminary' },
  { id: 'letters', label: 'Letters' },
  { id: 'accounts', label: 'Accounts' },
  { id: 'beneficiaries', label: 'Beneficiaries' },
  { id: 'documents', label: 'Document Index' },
  { id: 'scans', label: 'Scans' },
  { id: 'quality', label: 'Quality Check' },
] as const;

const WILL_TYPES = [
  { value: '', label: 'Select will type' },
  { value: 'original', label: 'Original' },
  { value: 'certified_copy', label: 'Certified Copy' },
  { value: 'not_applicable', label: 'Not Applicable' },
  { value: 'unknown', label: 'Unknown' },
];

const LETTER_TYPES = [
  { value: '', label: 'Select letters type' },
  { value: 'testamentary', label: 'Testamentary' },
  { value: 'dative', label: 'Dative' },
  { value: 'reseal', label: 'Reseal' },
  { value: 'unknown', label: 'Unknown' },
];

const YES_NO_UNKNOWN = [
  { value: '', label: 'Select' },
  { value: 'yes', label: 'Yes' },
  { value: 'no', label: 'No' },
  { value: 'unknown', label: 'Unknown' },
];

const YES_NO_NA = [
  { value: '', label: 'Select' },
  { value: 'yes', label: 'Yes' },
  { value: 'no', label: 'No' },
  { value: 'not_applicable', label: 'Not Applicable' },
];

const COMPLETENESS_OPTIONS = [
  { value: '', label: 'Select' },
  { value: 'yes', label: 'Yes' },
  { value: 'no', label: 'No' },
  { value: 'partially', label: 'Partially' },
];

const STATUS_OPTIONS = [
  { value: 'draft', label: 'Draft' },
  { value: 'captured', label: 'Captured' },
  { value: 'verified', label: 'Verified' },
  { value: 'needs_correction', label: 'Needs Correction' },
];

const EDITABLE_STATUSES = new Set<EstateStatus>([
  'draft',
  'captured',
  'submitted_quality_check',
  'reviewed',
  'needs_correction',
  'returned_for_correction',
]);

const SCAN_TYPES = [
  { value: 'file_cover', label: 'File Cover', folderKey: 'file_cover' },
  { value: 'document', label: 'Document', folderKey: 'other_documents' },
  { value: 'beneficiary_sheet', label: 'Beneficiary Sheet', folderKey: 'beneficiary_sheet' },
  { value: 'folio_register', label: 'Folio Register', folderKey: 'folio_register' },
  { value: 'preliminary_document', label: 'Preliminary Document', folderKey: 'preliminary_documents' },
  { value: 'letter_of_administration', label: 'Letter of Administration', folderKey: 'letters_of_administration' },
  { value: 'account_document', label: 'Account Document', folderKey: 'accounts' },
  { value: 'receipt', label: 'Receipt', folderKey: 'receipts_and_payments' },
  { value: 'correspondence', label: 'Correspondence', folderKey: 'correspondence' },
  { value: 'other', label: 'Other', folderKey: 'other_documents' },
];

const SCAN_QUALITIES = [
  { value: 'clear', label: 'Clear' },
  { value: 'fair', label: 'Fair' },
  { value: 'poor', label: 'Poor' },
  { value: 'rescan_required', label: 'Re-scan Required' },
];

const DOCUMENT_CATEGORIES = [
  { value: '', label: 'Optional category' },
  { value: 'death_notice', label: 'Death Notice' },
  { value: 'death_certificate', label: 'Death Certificate' },
  { value: 'will', label: 'Will' },
  { value: 'inventory', label: 'Inventory' },
  { value: 'executor_document', label: 'Executor Document' },
  { value: 'letter_of_administration', label: 'Letter of Administration' },
  { value: 'security_document', label: 'Security Document' },
  { value: 'meeting_notice', label: 'Meeting Notice' },
  { value: 'liquidation_distribution_account', label: 'Liquidation and Distribution Account' },
  { value: 'receipt', label: 'Receipt' },
  { value: 'government_receipt', label: 'Government Receipt' },
  { value: 'power_of_attorney', label: 'Power of Attorney' },
  { value: 'transfer_proof', label: 'Transfer Proof' },
  { value: 'beneficiary_document', label: 'Beneficiary Document' },
  { value: 'bank_document', label: 'Bank Document' },
  { value: 'correspondence', label: 'Correspondence' },
  { value: 'other', label: 'Other' },
];

const IDENTIFICATION_FIELDS: FieldConfig[] = [
  { key: 'estate_file_no', label: 'Estate File No.', required: true, placeholder: 'E/123/2026' },
  { key: 'deceased_first_names', label: 'Deceased First Name(s)', required: true },
  { key: 'deceased_surname', label: 'Deceased Surname', required: true },
  { key: 'masters_number', label: "Master's Number", required: true, placeholder: 'E/45/2026' },
  { key: 'cover_prefix', label: 'Cover Type / Prefix', placeholder: 'EH' },
  { key: 'officer_acting_as_master', label: 'Officer Acting as Master' },
  { key: 'executors', label: 'Name of Executor/s', type: 'textarea', placeholder: 'One executor per line' },
  { key: 'attorneys_bank', label: 'Attorney/s / Bank', type: 'textarea' },
  { key: 'region_office', label: 'Region / Office', type: 'select', options: ESTATE_OFFICE_SELECT_OPTIONS },
  { key: 'physical_file_location', label: 'Physical File Location' },
  { key: 'digitised_file_reference', label: 'Digitised File Reference' },
];

const PRELIMINARY_FIELDS: FieldConfig[] = [
  { key: 'death_notice_received_on', label: 'Death Notice Received On', type: 'date' },
  { key: 'death_notice_copies', label: 'Death Notice Copies', type: 'number' },
  { key: 'death_notice_fee', label: 'Death Notice Fee / Stamp Value' },
  { key: 'will_type', label: 'Will Type', type: 'select', options: WILL_TYPES },
  { key: 'will_received_on', label: 'Will Received On', type: 'date' },
  { key: 'will_copies', label: 'Will Copies' },
  { key: 'will_fee', label: 'Will Fee / Stamp Value' },
  { key: 'inventory_received_on', label: 'Inventory Received On', type: 'date' },
  { key: 'inventory_copies', label: 'Inventory Copies', type: 'number' },
  { key: 'inventory_fee', label: 'Inventory Fee / Stamp Value' },
  { key: 'external_death_certificate_received_on', label: 'Death Certificate Outside Eswatini Received On', type: 'date' },
  { key: 'remarks', label: 'Preliminary Remarks', type: 'textarea' },
];

const LETTER_FIELDS: FieldConfig[] = [
  { key: 'dative_meeting_advertised_on', label: 'Dative Meeting Advertised On', type: 'date' },
  { key: 'dative_meeting_held_on', label: 'Dative Meeting Held On', type: 'date' },
  { key: 'dative_meeting_fee', label: 'Dative Meeting Fee / Stamp Value' },
  { key: 'security_granted_on', label: 'Security Granted On', type: 'date' },
  { key: 'security_amount', label: 'Security Amount' },
  { key: 'security_remarks', label: 'Security Remarks', type: 'textarea' },
  { key: 'reseal_advert_date', label: 'Reseal Advert Date', type: 'date' },
  { key: 'reseal_section_reference', label: 'Reseal Section Reference' },
  { key: 'reseal_advert_expiry_date', label: 'Reseal Advert Expiry Date', type: 'date' },
  { key: 'letters_type', label: 'Letters of Administration Type', type: 'select', options: LETTER_TYPES },
  { key: 'letters_issued_on', label: 'Letters Issued On', type: 'date' },
  { key: 'letters_issue_fee', label: 'Letters Issue Fee / Stamp Value' },
  { key: 'linked_scanned_letter', label: 'Linked Scanned Letter' },
  { key: 'remarks', label: 'Remarks', type: 'textarea' },
];

const ACCOUNT_FIELDS: FieldConfig[] = [
  { key: 'first_ld_account_due_date', label: 'First L&D Account Due Date', type: 'date' },
  { key: 'first_ld_account_received_date', label: 'First L&D Account Received Date', type: 'date' },
  { key: 'first_ld_account_approved_note', label: 'First Account Approved Date / Note' },
  { key: 'executors_inventory_received_date', label: "Executor's Inventory Received Date", type: 'date' },
  { key: 'second_account_required', label: 'Second Account Required', type: 'select', options: YES_NO_UNKNOWN },
  { key: 'second_account_due_date', label: 'Second Account Due Date', type: 'date' },
  { key: 'second_account_received_date', label: 'Second Account Received Date', type: 'date' },
  { key: 'masters_fees_demanded', label: "Master's Fees Amount Demanded" },
  { key: 'masters_fees_paid', label: "Master's Fees Amount Paid" },
  { key: 'masters_fees_gr_number', label: "Master's Fees G.R. Number" },
  { key: 'ed_amount', label: 'E.D. Amount' },
  { key: 'ed_demanded', label: 'E.D. Amount Demanded' },
  { key: 'ed_paid', label: 'E.D. Amount Paid' },
  { key: 'ed_gr_number', label: 'E.D. G.R. Number' },
  { key: 'sd_amount', label: 'S.D. Amount' },
  { key: 'sd_demanded', label: 'S.D. Amount Demanded' },
  { key: 'sd_paid', label: 'S.D. Amount Paid' },
  { key: 'sd_gr_number', label: 'S.D. G.R. Number' },
  { key: 'acquittances_demanded', label: 'Acquittances Demanded Date / Note' },
  { key: 'acquittances_received', label: 'Acquittances Received Date / Note' },
  { key: 'power_of_attorney_endorsed_for_transfer', label: 'Power of Attorney Endorsed for Transfer' },
  { key: 'proof_of_transfer_received', label: 'Proof of Transfer Received' },
  { key: 'filed_note', label: 'Filed Date / Note' },
  { key: 'remarks', label: 'Accounts Remarks', type: 'textarea' },
];

const QUALITY_FIELDS: FieldConfig[] = [
  { key: 'digitised_by', label: 'Digitised By', required: true },
  { key: 'digitisation_date', label: 'Digitisation Date', type: 'date', required: true },
  { key: 'verified_by', label: 'Verified By' },
  { key: 'verification_date', label: 'Verification Date', type: 'date' },
  { key: 'physical_file_seen', label: 'Physical File Seen', type: 'select', required: true, options: YES_NO_UNKNOWN },
  { key: 'file_cover_captured', label: 'File Cover Captured', type: 'select', required: true, options: YES_NO_UNKNOWN },
  { key: 'beneficiary_register_captured', label: 'Beneficiary Register Captured', type: 'select', required: true, options: YES_NO_NA },
  { key: 'document_index_captured', label: 'Document Index Captured', type: 'select', required: true, options: YES_NO_NA },
  { key: 'all_available_documents_scanned', label: 'All Available Documents Scanned', type: 'select', required: true, options: COMPLETENESS_OPTIONS },
  { key: 'rescan_required', label: 'Re-scan Required', type: 'select', required: true, options: YES_NO_UNKNOWN },
  { key: 'data_capture_status', label: 'Data Capture Status', type: 'select', required: true, options: STATUS_OPTIONS },
  { key: 'quality_control_remarks', label: 'Quality Control Remarks', type: 'textarea' },
];

const ACCEPTED_SCAN_TYPES = '.pdf,.jpg,.jpeg,.png,.tif,.tiff';
const ESTATE_NO_PATTERN = /^[A-Za-z0-9][A-Za-z0-9/._ -]*$/;

function todayIso() {
  return new Date().toISOString().slice(0, 10);
}

function makeId() {
  return `${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

function updateValues(
  setter: Dispatch<SetStateAction<SectionValues>>,
  key: string,
  value: string,
) {
  setter((current) => ({ ...current, [key]: value }));
}

function compactObject(values: SectionValues) {
  return Object.fromEntries(
    Object.entries(values).filter(([, value]) => value !== ''),
  );
}

function splitLines(value: string) {
  return value
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean);
}

function safeNamePart(value: string) {
  return value.trim().replace(/[^A-Za-z0-9._-]+/g, '_').replace(/_+/g, '_').replace(/^[_\-.]+|[_\-.]+$/g, '') || 'Unknown';
}

function folderKeyForScanType(scanType: string) {
  return SCAN_TYPES.find((item) => item.value === scanType)?.folderKey || 'other_documents';
}

function formatFileSize(size: number) {
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${Math.round(size / 1024)} KB`;
  return `${(size / (1024 * 1024)).toFixed(1)} MB`;
}

function buildScanFile(scan: ScanAttachment, record: EstateFileRecord) {
  const extension = scan.file.name.includes('.') ? scan.file.name.split('.').pop() || 'bin' : 'bin';
  const datePart = (scan.scan_date || todayIso()).replace(/-/g, '');
  const folioPart = safeNamePart(scan.folio_no || 'NoFolio');
  const fileName = [
    safeNamePart(record.estate_file_no),
    safeNamePart(record.masters_number || 'NoMaster'),
    safeNamePart(scan.scan_type),
    folioPart,
    datePart,
    'V1',
  ].join('_');
  return new File([scan.file], `${fileName}.${extension}`, {
    type: scan.file.type || 'application/octet-stream',
  });
}

function asObject(value: unknown): Record<string, unknown> {
  return value && typeof value === 'object' && !Array.isArray(value)
    ? value as Record<string, unknown>
    : {};
}

function stringValue(value: unknown): string {
  if (value === null || value === undefined) return '';
  if (Array.isArray(value)) return value.map((item) => stringValue(item)).filter(Boolean).join('\n');
  if (typeof value === 'object') return JSON.stringify(value);
  return String(value);
}

function sectionValues(value: unknown): SectionValues {
  return Object.fromEntries(
    Object.entries(asObject(value)).map(([key, item]) => [key, stringValue(item)]),
  );
}

function beneficiaryRowsFromMetadata(value: unknown): BeneficiaryRow[] {
  if (!Array.isArray(value)) return [emptyBeneficiaryRow()];
  const rows = value
    .filter((item) => item && typeof item === 'object' && !Array.isArray(item))
    .map((item): BeneficiaryRow => {
      const row = asObject(item);
      return {
        id: makeId(),
        date: stringValue(row.date),
        name_of_beneficiary: stringValue(row.name_of_beneficiary),
        book_no: stringValue(row.book_no),
        folio_no: stringValue(row.folio_no),
        balance_to_date: stringValue(row.balance_to_date),
        remarks: stringValue(row.remarks),
      };
    });
  return rows.length ? rows : [emptyBeneficiaryRow()];
}

function documentRowsFromMetadata(value: unknown): DocumentIndexRow[] {
  if (!Array.isArray(value)) return [emptyDocumentRow()];
  const rows = value
    .filter((item) => item && typeof item === 'object' && !Array.isArray(item))
    .map((item): DocumentIndexRow => {
      const row = asObject(item);
      return {
        id: makeId(),
        folio_no: stringValue(row.folio_no),
        description_of_document: stringValue(row.description_of_document),
        signature_and_date: stringValue(row.signature_and_date),
        linked_scanned_document: stringValue(row.linked_scanned_document),
        document_category: stringValue(row.document_category),
        remarks: stringValue(row.remarks),
      };
    });
  return rows.length ? rows : [emptyDocumentRow()];
}

function scanAttachmentsFromMetadata(value: unknown): ExistingScanAttachment[] {
  if (!Array.isArray(value)) return [];
  return value.filter((item) => item && typeof item === 'object' && !Array.isArray(item)) as ExistingScanAttachment[];
}

function estateStatusValue(value: string | undefined): EstateStatus {
  return EDITABLE_STATUSES.has(value as EstateStatus) || value === 'verified'
    ? value as EstateStatus
    : 'draft';
}

function existingScanLabel(scan: ExistingScanAttachment, index: number) {
  return stringValue(scan.file_name) || stringValue(scan.document_description) || `Scan ${index + 1}`;
}

function FieldControl({
  field,
  value,
  scope,
  error,
  onChange,
}: {
  field: FieldConfig;
  value: string;
  scope: string;
  error?: string;
  onChange: (key: string, value: string) => void;
}) {
  const id = `${scope}-${field.key}`;
  const controlClassName = `estate-input${error ? ' estate-input-error' : ''}`;

  return (
    <label className="estate-field" htmlFor={id}>
      <span>
        {field.label}
        {field.required && <strong aria-hidden="true"> *</strong>}
      </span>
      {field.type === 'textarea' ? (
        <textarea
          id={id}
          className={controlClassName}
          value={value}
          rows={4}
          placeholder={field.placeholder}
          aria-invalid={!!error}
          onChange={(event) => onChange(field.key, event.target.value)}
        />
      ) : field.type === 'select' ? (
        <select
          id={id}
          className={controlClassName}
          value={value}
          aria-invalid={!!error}
          onChange={(event) => onChange(field.key, event.target.value)}
        >
          {(field.options || []).map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      ) : (
        <input
          id={id}
          className={controlClassName}
          type={field.type || 'text'}
          value={value}
          placeholder={field.placeholder}
          aria-invalid={!!error}
          onChange={(event) => onChange(field.key, event.target.value)}
        />
      )}
      {error && <span className="estate-field-error">{error}</span>}
    </label>
  );
}

function FieldGrid({
  fields,
  values,
  scope,
  errors,
  onChange,
}: {
  fields: FieldConfig[];
  values: SectionValues;
  scope: string;
  errors?: Record<string, string>;
  onChange: (key: string, value: string) => void;
}) {
  return (
    <div className="estate-field-grid">
      {fields.map((field) => (
        <FieldControl
          key={field.key}
          field={field}
          value={values[field.key] || ''}
          scope={scope}
          error={errors?.[field.key]}
          onChange={onChange}
        />
      ))}
    </div>
  );
}

function emptyBeneficiaryRow(): BeneficiaryRow {
  return {
    id: makeId(),
    date: '',
    name_of_beneficiary: '',
    book_no: '',
    folio_no: '',
    balance_to_date: '',
    remarks: '',
  };
}

function emptyDocumentRow(): DocumentIndexRow {
  return {
    id: makeId(),
    folio_no: '',
    description_of_document: '',
    signature_and_date: '',
    linked_scanned_document: '',
    document_category: '',
    remarks: '',
  };
}

export default function EstateCapture() {
  const { user, hasPermission } = useAuth();
  const { estateFileId } = useParams<{ estateFileId: string }>();
  const navigate = useNavigate();
  const { data: workspaces = [] } = useWorkspaces();
  const [activeTab, setActiveTab] = useState<(typeof TABS)[number]['id']>('identification');
  const [workspaceId, setWorkspaceId] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const isSubmittingRef = useRef(false);
  const [isLoadingRecord, setIsLoadingRecord] = useState(false);
  const [submitError, setSubmitError] = useState('');
  const [recordLoadError, setRecordLoadError] = useState('');
  const [lastRecord, setLastRecord] = useState<EstateFileRecord | null>(null);
  const activeEstateFileId = estateFileId || lastRecord?.id;
  const isEditMode = Boolean(activeEstateFileId);

  const [identification, setIdentification] = useState<SectionValues>({
    estate_file_no: '',
    deceased_first_names: '',
    deceased_surname: '',
    masters_number: '',
    cover_prefix: 'EH',
    officer_acting_as_master: '',
    executors: '',
    attorneys_bank: '',
    region_office: '',
    physical_file_location: '',
    digitised_file_reference: '',
  });
  const [preliminary, setPreliminary] = useState<SectionValues>({
    death_notice_received_on: '',
    death_notice_copies: '2',
    death_notice_fee: '.25c',
    will_type: '',
    will_received_on: '',
    will_copies: '2/3',
    will_fee: 'E1.00',
    inventory_received_on: '',
    inventory_copies: '2',
    inventory_fee: '.50c',
    external_death_certificate_received_on: '',
    remarks: '',
  });
  const [letters, setLetters] = useState<SectionValues>({
    dative_meeting_advertised_on: '',
    dative_meeting_held_on: '',
    dative_meeting_fee: '3.00',
    security_granted_on: '',
    security_amount: '',
    security_remarks: '',
    reseal_advert_date: '',
    reseal_section_reference: '',
    reseal_advert_expiry_date: '',
    letters_type: '',
    letters_issued_on: '',
    letters_issue_fee: '# 2.00',
    linked_scanned_letter: '',
    remarks: '',
  });
  const [accounts, setAccounts] = useState<SectionValues>({
    first_ld_account_due_date: '',
    first_ld_account_received_date: '',
    first_ld_account_approved_note: '',
    executors_inventory_received_date: '',
    second_account_required: '',
    second_account_due_date: '',
    second_account_received_date: '',
    masters_fees_demanded: '',
    masters_fees_paid: '',
    masters_fees_gr_number: '',
    ed_amount: '',
    ed_demanded: '',
    ed_paid: '',
    ed_gr_number: '',
    sd_amount: '',
    sd_demanded: '',
    sd_paid: '',
    sd_gr_number: '',
    acquittances_demanded: '',
    acquittances_received: '',
    power_of_attorney_endorsed_for_transfer: '',
    proof_of_transfer_received: '',
    filed_note: '',
    remarks: '',
  });
  const [quality, setQuality] = useState<SectionValues>({
    digitised_by: user?.display_name || user?.email || '',
    digitisation_date: todayIso(),
    verified_by: '',
    verification_date: '',
    physical_file_seen: '',
    file_cover_captured: '',
    beneficiary_register_captured: '',
    document_index_captured: '',
    all_available_documents_scanned: '',
    rescan_required: '',
    data_capture_status: 'draft',
    quality_control_remarks: '',
  });
  const [beneficiaries, setBeneficiaries] = useState<BeneficiaryRow[]>([emptyBeneficiaryRow()]);
  const [documents, setDocuments] = useState<DocumentIndexRow[]>([emptyDocumentRow()]);
  const [scans, setScans] = useState<ScanAttachment[]>([]);
  const [existingScannedAttachments, setExistingScannedAttachments] = useState<ExistingScanAttachment[]>([]);

  const upload = useUpload('', (progress) => {
    if (!progress.id) return;
    setScans((current) =>
      current.map((scan) =>
        scan.id === progress.id
          ? { ...scan, progress: progress.progress, status: progress.status || scan.status, error: progress.error || null }
          : scan,
      ),
    );
  });

  const canCreateFile = hasPermission('file.create');
  const canEditFile = hasPermission('file.edit.draft') || hasPermission('file.edit.returned');
  const canSaveRecord = isEditMode ? canEditFile : canCreateFile;
  const canSubmitQualityCheck = hasPermission('file.submit_quality_check');
  const canReturnCorrection = hasPermission('file.return_correction');
  const canVerifyFile = hasPermission('file.verify');
  const canUploadScans = hasPermission('scans.upload');

  useEffect(() => {
    if (!isEditMode && !workspaceId && workspaces[0]) {
      setWorkspaceId(workspaces[0].id);
    }
  }, [isEditMode, workspaceId, workspaces]);

  useEffect(() => {
    if (!estateFileId) return;
    let isActive = true;
    setIsLoadingRecord(true);
    setRecordLoadError('');
    estateFilesApi.get(estateFileId)
      .then((response) => {
        if (!isActive) return;
        const record = response.data as EstateFileRecord;
        const recordMetadata = asObject(record.metadata);
        const identificationMetadata = sectionValues(recordMetadata.file_identification);
        const qualityMetadata = sectionValues(recordMetadata.quality_check);
        setLastRecord(record);
        setWorkspaceId(record.workspace_id);
        setIdentification((current) => ({
          ...current,
          ...identificationMetadata,
          estate_file_no: record.estate_file_no || identificationMetadata.estate_file_no || '',
          deceased_first_names: record.deceased_first_names || identificationMetadata.deceased_first_names || '',
          deceased_surname: record.deceased_surname || identificationMetadata.deceased_surname || '',
          masters_number: record.masters_number || identificationMetadata.masters_number || '',
        }));
        setPreliminary((current) => ({ ...current, ...sectionValues(recordMetadata.preliminary) }));
        setLetters((current) => ({ ...current, ...sectionValues(recordMetadata.letters_of_administration) }));
        setAccounts((current) => ({ ...current, ...sectionValues(recordMetadata.accounts) }));
        setQuality((current) => ({
          ...current,
          ...qualityMetadata,
          data_capture_status: qualityMetadata.data_capture_status || estateStatusValue(record.digitisation_status),
        }));
        setBeneficiaries(beneficiaryRowsFromMetadata(recordMetadata.beneficiary_register));
        setDocuments(documentRowsFromMetadata(recordMetadata.document_index));
        setExistingScannedAttachments(scanAttachmentsFromMetadata(recordMetadata.scanned_attachments));
      })
      .catch(() => {
        if (!isActive) return;
        setRecordLoadError('Could not load this estate file for editing.');
        toast.error('Estate file could not be loaded');
      })
      .finally(() => {
        if (isActive) setIsLoadingRecord(false);
      });
    return () => {
      isActive = false;
    };
  }, [estateFileId]);

  useEffect(() => {
    setQuality((current) => ({
      ...current,
      digitised_by: current.digitised_by || user?.display_name || user?.email || '',
    }));
  }, [user?.display_name, user?.email]);

  const deceasedFullName = useMemo(
    () => `${identification.deceased_first_names || ''} ${identification.deceased_surname || ''}`.trim(),
    [identification.deceased_first_names, identification.deceased_surname],
  );

  const identifierErrors = useMemo(() => {
    const errors: Record<string, string> = {};
    if (!identification.estate_file_no.trim()) {
      errors.estate_file_no = 'Estate file number is required';
    } else if (!ESTATE_NO_PATTERN.test(identification.estate_file_no.trim())) {
      errors.estate_file_no = 'Use letters, numbers, slash, dot, dash, underscore, or spaces';
    }
    if (!identification.deceased_first_names.trim()) {
      errors.deceased_first_names = 'First name is required';
    }
    if (!identification.deceased_surname.trim()) {
      errors.deceased_surname = 'Surname is required';
    }
    if (!identification.masters_number.trim()) {
      errors.masters_number = "Master's number is required where available";
    }
    return errors;
  }, [identification]);

  const qualityErrors = useMemo(() => {
    const errors: Record<string, string> = {};
    QUALITY_FIELDS.filter((field) => field.required).forEach((field) => {
      if (!quality[field.key]?.trim()) {
        errors[field.key] = 'Required';
      }
    });
    return errors;
  }, [quality]);

  const blockingErrors = Object.keys(identifierErrors).length > 0 || !workspaceId;

  const metadata = useMemo(() => ({
    file_identification: {
      ...compactObject(identification),
      estate_of_late: deceasedFullName,
      executors: splitLines(identification.executors || ''),
    },
    preliminary: compactObject(preliminary),
    letters_of_administration: compactObject(letters),
    accounts: compactObject(accounts),
    beneficiary_register_header: {
      estate_late: deceasedFullName,
      file_number: identification.estate_file_no,
    },
    beneficiary_register: beneficiaries
      .map(({ id, ...row }) => row)
      .filter((row) => Object.values(row).some(Boolean)),
    document_index: documents
      .map(({ id, ...row }) => row)
      .filter((row) => Object.values(row).some(Boolean)),
    scanned_attachments: [
      ...existingScannedAttachments,
      ...scans.map((scan) => ({
        scan_type: scan.scan_type,
        file_name: scan.file.name,
        file_size: scan.file.size,
        original_page_number: scan.original_page_number,
        folio_no: scan.folio_no,
        document_description: scan.document_description,
        scan_date: scan.scan_date,
        scanned_by: user?.display_name || user?.email || '',
        scan_quality: scan.scan_quality,
        remarks: scan.remarks,
      })),
    ],
    quality_check: compactObject(quality),
  }), [accounts, beneficiaries, deceasedFullName, documents, existingScannedAttachments, identification, letters, preliminary, quality, scans, user?.display_name, user?.email]);

  const updateBeneficiary = (id: string, key: keyof Omit<BeneficiaryRow, 'id'>, value: string) => {
    setBeneficiaries((current) => current.map((row) => (row.id === id ? { ...row, [key]: value } : row)));
  };

  const updateDocument = (id: string, key: keyof Omit<DocumentIndexRow, 'id'>, value: string) => {
    setDocuments((current) => current.map((row) => (row.id === id ? { ...row, [key]: value } : row)));
  };

  const updateScan = (id: string, key: keyof Omit<ScanAttachment, 'id' | 'file' | 'status' | 'progress' | 'error'>, value: string) => {
    setScans((current) => current.map((scan) => (scan.id === id ? { ...scan, [key]: value } : scan)));
  };

  const addScans = (event: ChangeEvent<HTMLInputElement>) => {
    if (!canUploadScans) {
      event.target.value = '';
      toast.error('You do not have permission to upload scanned documents');
      return;
    }
    const files = Array.from(event.target.files || []);
    event.target.value = '';
    if (!files.length) return;
    setScans((current) => [
      ...current,
      ...files.map((file): ScanAttachment => ({
        id: makeId(),
        file,
        scan_type: 'file_cover',
        original_page_number: '',
        folio_no: '',
        document_description: '',
        scan_date: todayIso(),
        scan_quality: 'clear',
        remarks: '',
        status: 'pending',
        progress: 0,
        error: null,
      })),
    ]);
  };

  const uploadScans = async (record: EstateFileRecord) => {
    for (const scan of scans) {
      const folderKey = folderKeyForScanType(scan.scan_type);
      const folder = record.scan_folders[folderKey] || record.scan_folders.other_documents;
      if (!folder) {
        setScans((current) =>
          current.map((item) =>
            item.id === scan.id ? { ...item, status: 'failed', error: 'No scan folder returned' } : item,
          ),
        );
        continue;
      }
      setScans((current) =>
        current.map((item) =>
          item.id === scan.id ? { ...item, status: 'uploading', progress: 0, error: null } : item,
        ),
      );
      try {
        const renamedFile = buildScanFile(scan, record);
        await upload.mutateAsync({
          file: renamedFile,
          folderId: folder.id,
          displayName: renamedFile.name,
          progressId: scan.id,
        });
        setScans((current) =>
          current.map((item) =>
            item.id === scan.id ? { ...item, status: 'complete', progress: 100, error: null } : item,
          ),
        );
      } catch {
        setScans((current) =>
          current.map((item) =>
            item.id === scan.id ? { ...item, status: 'failed', error: 'Upload failed' } : item,
          ),
        );
      }
    }
  };

  const submit = async (statusValue?: EstateStatus) => {
    if (isSubmittingRef.current) return;
    setSubmitError('');
    const nextStatus = statusValue || estateStatusValue(lastRecord?.digitisation_status);
    if (!canSaveRecord) {
      setSubmitError(isEditMode
        ? 'You do not have permission to edit estate digitisation records.'
        : 'You do not have permission to create estate digitisation records.');
      return;
    }
    if (nextStatus === 'captured' && !canSubmitQualityCheck) {
      setSubmitError('You do not have permission to submit estate files for quality check.');
      return;
    }
    if (nextStatus === 'needs_correction' && !canReturnCorrection) {
      setSubmitError('You do not have permission to return estate files for correction.');
      return;
    }
    if (nextStatus === 'verified' && !canVerifyFile) {
      setSubmitError('You do not have permission to verify estate files.');
      return;
    }
    if (blockingErrors) {
      setActiveTab('identification');
      setSubmitError('Complete the primary identifiers before saving.');
      return;
    }
    const recordId = activeEstateFileId;
    const wasUpdating = Boolean(recordId);
    isSubmittingRef.current = true;
    setIsSubmitting(true);
    try {
      const updatePayload = {
        estate_file_no: identification.estate_file_no.trim(),
        deceased_first_names: identification.deceased_first_names.trim(),
        deceased_surname: identification.deceased_surname.trim(),
        masters_number: identification.masters_number.trim() || null,
        digitisation_status: nextStatus,
        metadata: {
          ...metadata,
          quality_check: {
            ...metadata.quality_check,
            data_capture_status: nextStatus,
          },
        },
      };
      const response = recordId
        ? await estateFilesApi.update(recordId, updatePayload)
        : await estateFilesApi.create({
          workspace_id: workspaceId,
          ...updatePayload,
        });
      const record = response.data as EstateFileRecord;
      setLastRecord(record);
      if (!recordId) {
        navigate(`/estate-capture/${record.id}`, { replace: true });
      }
      if (scans.length > 0) {
        await uploadScans(record);
      }
      toast.success(wasUpdating ? 'Estate file updated' : 'Estate file captured and folder created');
    } catch {
      setSubmitError(isEditMode
        ? 'Could not update the estate file. It may be verified or you may not have permission.'
        : 'Could not save the estate file. Check the connection and try again.');
      toast.error(isEditMode ? 'Estate update failed' : 'Estate capture failed');
    } finally {
      isSubmittingRef.current = false;
      setIsSubmitting(false);
    }
  };

  return (
    <div className="estate-capture">
      {!canSaveRecord && (
        <div className="estate-alert estate-alert-error" role="alert">
          You do not have permission to perform this action.
        </div>
      )}
      {recordLoadError && <div className="estate-alert estate-alert-error" role="alert">{recordLoadError}</div>}
      {isLoadingRecord && <div className="estate-alert" role="status">Loading estate file...</div>}
      <section className="estate-record-header" aria-labelledby="estate-capture-title">
        <div>
          <h1 id="estate-capture-title">
            {isEditMode ? 'Edit Estate File Digitisation' : 'Master of the High Court - Estate File Digitisation'}
          </h1>
          <p>
            Estate File No: <strong>{identification.estate_file_no || 'Not captured'}</strong>
            <span aria-hidden="true"> | </span>
            Master&apos;s No: <strong>{identification.masters_number || 'Not captured'}</strong>
            <span aria-hidden="true"> | </span>
            Estate of the Late: <strong>{deceasedFullName || 'Not captured'}</strong>
          </p>
        </div>
        <div className="estate-header-actions">
          <label className="estate-field estate-workspace-field" htmlFor="estate-workspace">
            <span>Workspace</span>
            <select
              id="estate-workspace"
              className="estate-input"
              value={workspaceId}
              onChange={(event) => setWorkspaceId(event.target.value)}
              disabled={isEditMode}
            >
              {workspaces.length === 0 && <option value="">No workspace available</option>}
              {workspaces.map((workspace) => (
                <option key={workspace.id} value={workspace.id}>
                  {workspace.name}
                </option>
              ))}
            </select>
          </label>
          <button className="estate-secondary-button" type="button" onClick={() => void submit(isEditMode ? undefined : 'draft')} disabled={isSubmitting || isLoadingRecord || !canSaveRecord}>
            {isEditMode ? 'Save Changes' : 'Save Draft'}
          </button>
          <button className="estate-primary-button" type="button" onClick={() => void submit('captured')} disabled={isSubmitting || isLoadingRecord || !canSaveRecord || !canSubmitQualityCheck}>
            Mark Capture Complete
          </button>
        </div>
      </section>

      {submitError && <div className="estate-alert estate-alert-error" role="alert">{submitError}</div>}
      {lastRecord && (
        <div className="estate-alert estate-alert-success" role="status">
          <span>
            Folder {isEditMode ? 'linked' : 'created'}: <strong>{lastRecord.folder_name}</strong>
            {lastRecord.duplicate_candidates.length > 0 && ` - ${lastRecord.duplicate_candidates.length} possible duplicate found`}
          </span>
          <Link to={`/files/${lastRecord.folder_id}`}>Open folder</Link>
        </div>
      )}

      <nav className="estate-tabs" aria-label="Estate capture sections">
        {TABS.map((tab) => (
          <button
            key={tab.id}
            type="button"
            className={activeTab === tab.id ? 'active' : ''}
            onClick={() => setActiveTab(tab.id)}
          >
            {tab.label}
          </button>
        ))}
      </nav>

      <main className="estate-panel">
        {activeTab === 'identification' && (
          <section aria-labelledby="identification-heading">
            <div className="estate-section-heading">
              <h2 id="identification-heading">File Identification</h2>
              <p>Capture the top of the physical cover exactly as written.</p>
            </div>
            <FieldGrid
              fields={IDENTIFICATION_FIELDS}
              values={identification}
              scope="identification"
              errors={identifierErrors}
              onChange={(key, value) => updateValues(setIdentification, key, value)}
            />
          </section>
        )}

        {activeTab === 'preliminary' && (
          <section aria-labelledby="preliminary-heading">
            <div className="estate-section-heading">
              <h2 id="preliminary-heading">Preliminary Documents</h2>
              <p>Record received dates, copy counts, fee values, and unclear handwritten notes.</p>
            </div>
            <FieldGrid
              fields={PRELIMINARY_FIELDS}
              values={preliminary}
              scope="preliminary"
              onChange={(key, value) => updateValues(setPreliminary, key, value)}
            />
          </section>
        )}

        {activeTab === 'letters' && (
          <section aria-labelledby="letters-heading">
            <div className="estate-section-heading">
              <h2 id="letters-heading">Letters of Administration</h2>
              <p>Capture dative meeting, security, reseal, and issued letters entries.</p>
            </div>
            <FieldGrid
              fields={LETTER_FIELDS}
              values={letters}
              scope="letters"
              onChange={(key, value) => updateValues(setLetters, key, value)}
            />
          </section>
        )}

        {activeTab === 'accounts' && (
          <section aria-labelledby="accounts-heading">
            <div className="estate-section-heading">
              <h2 id="accounts-heading">Accounts</h2>
              <p>Preserve account checklist dates, fee amounts, receipt numbers, and final filing notes.</p>
            </div>
            <FieldGrid
              fields={ACCOUNT_FIELDS}
              values={accounts}
              scope="accounts"
              onChange={(key, value) => updateValues(setAccounts, key, value)}
            />
          </section>
        )}

        {activeTab === 'beneficiaries' && (
          <section aria-labelledby="beneficiaries-heading">
            <div className="estate-section-heading estate-row-heading">
              <div>
                <h2 id="beneficiaries-heading">Beneficiary Register</h2>
                <p>Estate late and file number are derived from the primary identifiers.</p>
              </div>
              <button type="button" className="estate-secondary-button" onClick={() => setBeneficiaries((current) => [...current, emptyBeneficiaryRow()])}>
                Add Beneficiary Row
              </button>
            </div>
            <div className="estate-derived-strip">
              <span>Estate Late: <strong>{deceasedFullName || 'Not captured'}</strong></span>
              <span>File Number: <strong>{identification.estate_file_no || 'Not captured'}</strong></span>
            </div>
            <div className="estate-table-wrap">
              <table className="estate-edit-table">
                <thead>
                  <tr>
                    <th>Date</th>
                    <th>Name of Beneficiary</th>
                    <th>Book No.</th>
                    <th>Folio No.</th>
                    <th>Balance to Date</th>
                    <th>Remarks</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {beneficiaries.map((row) => (
                    <tr key={row.id}>
                      <td><input type="date" value={row.date} onChange={(event) => updateBeneficiary(row.id, 'date', event.target.value)} /></td>
                      <td><input value={row.name_of_beneficiary} onChange={(event) => updateBeneficiary(row.id, 'name_of_beneficiary', event.target.value)} /></td>
                      <td><input value={row.book_no} onChange={(event) => updateBeneficiary(row.id, 'book_no', event.target.value)} /></td>
                      <td><input value={row.folio_no} onChange={(event) => updateBeneficiary(row.id, 'folio_no', event.target.value)} /></td>
                      <td><input value={row.balance_to_date} onChange={(event) => updateBeneficiary(row.id, 'balance_to_date', event.target.value)} /></td>
                      <td><input value={row.remarks} onChange={(event) => updateBeneficiary(row.id, 'remarks', event.target.value)} /></td>
                      <td>
                        <button type="button" onClick={() => setBeneficiaries((current) => current.filter((item) => item.id !== row.id))} disabled={beneficiaries.length === 1}>
                          Remove
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        )}

        {activeTab === 'documents' && (
          <section aria-labelledby="documents-heading">
            <div className="estate-section-heading estate-row-heading">
              <div>
                <h2 id="documents-heading">Document Index / Folio Register</h2>
                <p>Capture folio entries exactly as they appear on the physical register.</p>
              </div>
              <button type="button" className="estate-secondary-button" onClick={() => setDocuments((current) => [...current, emptyDocumentRow()])}>
                Add Document Row
              </button>
            </div>
            <div className="estate-table-wrap">
              <table className="estate-edit-table">
                <thead>
                  <tr>
                    <th>Folio No.</th>
                    <th>Description of Document</th>
                    <th>Signature & Date</th>
                    <th>Linked Scanned Document</th>
                    <th>Category</th>
                    <th>Remarks</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {documents.map((row) => (
                    <tr key={row.id}>
                      <td><input value={row.folio_no} onChange={(event) => updateDocument(row.id, 'folio_no', event.target.value)} /></td>
                      <td><input value={row.description_of_document} onChange={(event) => updateDocument(row.id, 'description_of_document', event.target.value)} /></td>
                      <td><input value={row.signature_and_date} onChange={(event) => updateDocument(row.id, 'signature_and_date', event.target.value)} /></td>
                      <td><input value={row.linked_scanned_document} onChange={(event) => updateDocument(row.id, 'linked_scanned_document', event.target.value)} /></td>
                      <td>
                        <select value={row.document_category} onChange={(event) => updateDocument(row.id, 'document_category', event.target.value)}>
                          {DOCUMENT_CATEGORIES.map((category) => (
                            <option key={category.value} value={category.value}>{category.label}</option>
                          ))}
                        </select>
                      </td>
                      <td><input value={row.remarks} onChange={(event) => updateDocument(row.id, 'remarks', event.target.value)} /></td>
                      <td>
                        <button type="button" onClick={() => setDocuments((current) => current.filter((item) => item.id !== row.id))} disabled={documents.length === 1}>
                          Remove
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        )}

        {activeTab === 'scans' && (
          <section aria-labelledby="scans-heading">
            <div className="estate-section-heading estate-row-heading">
              <div>
                <h2 id="scans-heading">Scanned File Attachments</h2>
                <p>Scans are renamed and routed into the generated estate folder after save.</p>
              </div>
              <label className={`estate-upload-button${!canUploadScans ? ' disabled' : ''}`}>
                Add Scans
                <input type="file" multiple accept={ACCEPTED_SCAN_TYPES} onChange={addScans} disabled={!canUploadScans} />
              </label>
            </div>
            {existingScannedAttachments.length > 0 && (
              <div className="estate-existing-scan-list" aria-label="Existing scanned attachments">
                <strong>Existing scans</strong>
                {existingScannedAttachments.map((scan, index) => (
                  <span key={`${existingScanLabel(scan, index)}-${index}`}>
                    {existingScanLabel(scan, index)}
                    {stringValue(scan.scan_quality) && ` - ${stringValue(scan.scan_quality)}`}
                  </span>
                ))}
              </div>
            )}
            {scans.length === 0 ? (
              <div className="estate-empty-state">{existingScannedAttachments.length ? 'No new scans selected.' : 'No scans selected.'}</div>
            ) : (
              <div className="estate-scan-list">
                {scans.map((scan) => (
                  <article key={scan.id} className="estate-scan-row">
                    <div className="estate-scan-title">
                      <strong>{scan.file.name}</strong>
                      <span>{formatFileSize(scan.file.size)}</span>
                      <span className={`estate-upload-status ${scan.status}`}>{scan.status}</span>
                    </div>
                    <div className="estate-scan-grid">
                      <label>
                        <span>Scan Type *</span>
                        <select value={scan.scan_type} onChange={(event) => updateScan(scan.id, 'scan_type', event.target.value)}>
                          {SCAN_TYPES.map((type) => <option key={type.value} value={type.value}>{type.label}</option>)}
                        </select>
                      </label>
                      <label>
                        <span>Original Page Number</span>
                        <input type="number" value={scan.original_page_number} onChange={(event) => updateScan(scan.id, 'original_page_number', event.target.value)} />
                      </label>
                      <label>
                        <span>Folio Number</span>
                        <input value={scan.folio_no} onChange={(event) => updateScan(scan.id, 'folio_no', event.target.value)} />
                      </label>
                      <label>
                        <span>Document Description</span>
                        <input value={scan.document_description} onChange={(event) => updateScan(scan.id, 'document_description', event.target.value)} />
                      </label>
                      <label>
                        <span>Scan Date *</span>
                        <input type="date" value={scan.scan_date} onChange={(event) => updateScan(scan.id, 'scan_date', event.target.value)} />
                      </label>
                      <label>
                        <span>Scan Quality *</span>
                        <select value={scan.scan_quality} onChange={(event) => updateScan(scan.id, 'scan_quality', event.target.value)}>
                          {SCAN_QUALITIES.map((qualityOption) => <option key={qualityOption.value} value={qualityOption.value}>{qualityOption.label}</option>)}
                        </select>
                      </label>
                      <label className="estate-scan-wide">
                        <span>Remarks</span>
                        <input value={scan.remarks} onChange={(event) => updateScan(scan.id, 'remarks', event.target.value)} />
                      </label>
                    </div>
                    {scan.status === 'uploading' && <progress value={scan.progress} max={100}>{scan.progress}%</progress>}
                    {scan.error && <div className="estate-field-error">{scan.error}</div>}
                    <button type="button" className="estate-link-button" onClick={() => setScans((current) => current.filter((item) => item.id !== scan.id))}>
                      Remove scan
                    </button>
                  </article>
                ))}
              </div>
            )}
          </section>
        )}

        {activeTab === 'quality' && (
          <section aria-labelledby="quality-heading">
            <div className="estate-section-heading">
              <h2 id="quality-heading">Digitisation Metadata and Quality Check</h2>
              <p>Record who captured the file and whether the digital copy matches the physical file.</p>
            </div>
            <FieldGrid
              fields={QUALITY_FIELDS}
              values={quality}
              scope="quality"
              errors={qualityErrors}
              onChange={(key, value) => updateValues(setQuality, key, value)}
            />
            <div className="estate-quality-actions">
              <button className="estate-secondary-button" type="button" onClick={() => void submit('needs_correction')} disabled={isSubmitting || !lastRecord || !canReturnCorrection}>
                Request Correction
              </button>
              <button className="estate-secondary-button" type="button" onClick={() => void submit('captured')} disabled={isSubmitting || isLoadingRecord || !canSaveRecord || !canSubmitQualityCheck}>
                Send for Verification
              </button>
              <button className="estate-primary-button" type="button" onClick={() => void submit('verified')} disabled={isSubmitting || !lastRecord || !canVerifyFile}>
                Mark Verified
              </button>
            </div>
          </section>
        )}
      </main>

      <aside className="estate-side-summary" aria-label="Capture readiness">
        <h2>Capture Status</h2>
        <ul>
          <li className={!identifierErrors.estate_file_no ? 'ok' : 'warn'}>Estate file number</li>
          <li className={identification.deceased_first_names && identification.deceased_surname ? 'ok' : 'warn'}>Deceased full name</li>
          <li className={!identifierErrors.masters_number ? 'ok' : 'warn'}>Master&apos;s number</li>
          <li className={scans.length > 0 || existingScannedAttachments.length > 0 ? 'ok' : 'warn'}>Scanned cover or documents</li>
          <li className={Object.keys(qualityErrors).length === 0 ? 'ok' : 'warn'}>Quality checklist</li>
        </ul>
        {lastRecord?.duplicate_candidates.length ? (
          <div className="estate-duplicate-box">
            <strong>Possible duplicates</strong>
            {lastRecord.duplicate_candidates.map((candidate) => (
              <span key={candidate.id}>
                {candidate.estate_file_no} - {candidate.deceased_full_name}
              </span>
            ))}
          </div>
        ) : null}
        <div className="estate-folder-preview">
          <span>Folder key</span>
          <strong>{identification.estate_file_no ? safeNamePart(`${identification.estate_file_no}_${deceasedFullName}`) : 'Generated after save'}</strong>
        </div>
      </aside>
    </div>
  );
}
