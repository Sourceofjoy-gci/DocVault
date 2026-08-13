export interface User {
  id: string;
  email: string;
  display_name: string;
  role: 'admin' | 'editor' | 'viewer';
  is_active: boolean;
  roles?: string[];
  role_slugs?: string[];
  permissions?: string[];
  station_ids?: string[];
  stations?: Station[];
}

export interface Station {
  id: string;
  label: string;
}

export interface AdminUserSummary {
  total: number;
  active: number;
  inactive: number;
  admins: number;
  editors: number;
  viewers: number;
}

export interface BusinessRole {
  id: string;
  role_name: string;
  slug: string;
  description: string;
  role_level: number;
  is_system_role: boolean;
  permissions: string[];
}

export interface BusinessPermission {
  id: string;
  permission_key: string;
  permission_name: string;
  module: string;
  description: string;
}

export interface StorageQuota {
  id: string;
  scope_type: 'global' | 'workspace' | 'user';
  scope_id: string | null;
  limit_bytes: number;
  created_by_id: string;
  created_at: string;
  updated_at: string;
}

export interface StorageSummary {
  total_storage_bytes: number;
  file_count: number;
  workspace_id: string | null;
  quotas: StorageQuota[];
}

export interface SystemHealthCheck {
  status: 'ok' | 'degraded' | 'error';
  message: string;
  details: Record<string, unknown>;
}

export interface SystemHealth {
  status: 'healthy' | 'degraded';
  checks: Record<string, SystemHealthCheck>;
}

export interface ApiToken {
  id: string;
  name: string;
  token_prefix: string;
  scopes: string[];
  created_at: string;
  last_used_at: string | null;
  expires_at: string | null;
  revoked_at: string | null;
  token?: string;
}

export interface WebhookEndpoint {
  id: string;
  url: string;
  events: string[];
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface WebhookDelivery {
  id: string;
  webhook_id: string;
  event_type: string;
  payload: Record<string, unknown>;
  signature: string;
  status: string;
  attempt_count: number;
  last_error: string | null;
  created_at: string;
  updated_at: string;
}

export interface ImportExportJob {
  id: string;
  job_type: 'import' | 'export';
  status: string;
  workspace_id: string;
  created_by_id: string;
  parameters: Record<string, unknown>;
  result: Record<string, unknown> | null;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
}

export interface BackupJob {
  id: string;
  operation: 'backup' | 'restore';
  status: string;
  source_backup_id: string | null;
  requested_by_id: string;
  parameters: Record<string, unknown>;
  manifest: Record<string, unknown> | null;
  result: Record<string, unknown> | null;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
}

export interface SyncDevice {
  id: string;
  name: string;
  platform: string;
  selective_sync: Record<string, unknown>;
  bandwidth_preference: string;
  offline_enabled: boolean;
  is_revoked: boolean;
  last_seen_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface SyncEvent {
  id: string;
  device_id: string | null;
  resource_type: string;
  resource_id: string;
  event_type: string;
  revision: number;
  payload: Record<string, unknown>;
  created_at: string;
}

export interface Workspace {
  id: string;
  name: string;
  type: 'personal' | 'team' | 'department' | 'records' | 'archived';
  owner_id: string;
  owner_display_name?: string | null;
  owner_email?: string | null;
  created_at: string;
  is_deleted?: boolean;
  folder_count?: number;
  file_count?: number;
  storage_bytes?: number;
  last_activity_at?: string | null;
}

export interface Folder {
  id: string;
  name: string;
  parent_id: string | null;
  workspace_id: string;
  created_by_id: string;
  created_at: string;
  updated_at: string;
  is_deleted: boolean;
  deleted_at: string | null;
}

export interface FolderReference {
  id: string;
  name: string;
  parent_id: string | null;
  workspace_id: string;
}

export interface EstateDuplicateCandidate {
  id: string;
  estate_file_no: string;
  deceased_full_name: string;
  masters_number: string | null;
  folder_id: string;
  folder_name: string;
}

export interface EstateFileRecord {
  id: string;
  workspace_id: string;
  folder_id: string;
  estate_file_no: string;
  deceased_first_names: string;
  deceased_surname: string;
  deceased_full_name: string;
  masters_number: string | null;
  folder_name: string;
  folder_path: FolderReference[];
  scan_folders: Record<string, FolderReference>;
  digitisation_status: string;
  metadata: Record<string, unknown>;
  duplicate_candidates: EstateDuplicateCandidate[];
  created_by_id: string;
  updated_by_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface EstateFileCreatePayload {
  workspace_id: string;
  estate_file_no: string;
  deceased_first_names: string;
  deceased_surname: string;
  masters_number?: string | null;
  digitisation_status: string;
  metadata: Record<string, unknown>;
}

export interface EstateReportFilters {
  q?: string;
  date_from?: string;
  date_to?: string;
  region?: string;
  office?: string;
  assigned_officer?: string;
  digitisation_status?: string;
  verification_status?: string;
  physical_file_location?: string;
  scan_quality?: string;
  missing_documents?: boolean;
  duplicate_warnings?: boolean;
}

export interface EstateDashboardCardSet {
  total_files_registered: number;
  files_not_yet_started: number;
  files_currently_being_captured: number;
  files_with_scanned_covers_uploaded: number;
  files_awaiting_quality_check: number;
  files_sent_for_verification: number;
  files_verified: number;
  files_requiring_correction: number;
  files_completed: number;
  files_with_missing_key_metadata: number;
  files_with_poor_scan_quality: number;
  files_with_duplicate_file_number_warnings: number;
}

export interface EstateDashboard {
  cards: EstateDashboardCardSet;
  status_distribution: Array<{ status: string; count: number }>;
  scan_quality: Array<{ quality: string; count: number }>;
  verification_aging: Array<{ status: string; count: number }>;
  completion_trend: Array<{ date: string; completed_files: number }>;
  supervisor_metrics: {
    files_completed_this_period: number;
    verification_overdue: number;
    average_files_captured_per_day: number;
    average_documents_scanned_per_day: number;
    correction_rate: number;
    rescan_rate: number;
  };
}

export interface EstateFileStatusReportRow {
  id: string;
  estate_file_no: string;
  masters_number: string | null;
  estate_of_late: string;
  region_or_office: string;
  physical_file_location: string;
  assigned_officer: string;
  date_received_for_digitisation: string | null;
  capture_status: string;
  digitisation_status: string;
  verification_status: string;
  documents_uploaded: number;
  scan_quality: string;
  last_updated_date: string | null;
  current_action_required: string;
  action_required: string;
  missing_key_metadata: boolean;
  missing_documents: boolean;
  poor_scan_quality: boolean;
  duplicate_file_warning: boolean;
}

export interface EstateScannedDocumentReportRow {
  estate_file_id: string;
  estate_file_no: string;
  masters_number: string | null;
  document_type: string;
  folio_no: string;
  file_name: string;
  scan_date: string;
  scanned_by: string;
  scan_quality: string;
  rescan_required: boolean;
  missing_classification: boolean;
  duplicate_uploaded_scan: boolean;
  remarks: string;
}

export interface EstateDocumentIndexReportRow {
  estate_file_id: string;
  estate_file_no: string;
  masters_number: string | null;
  number_of_folio_entries_captured: number;
  folio_numbers_missing_scanned_documents: string[];
  scanned_documents_missing_folio_numbers: string[];
  document_descriptions_captured: string;
  signature_and_date_captured: string;
  unclear_entries: number;
  remarks: string;
}

export interface EstateBeneficiaryRegisterReportRow {
  estate_file_id: string;
  estate_file_no: string;
  estate_of_late: string;
  beneficiary_entries_captured: number;
  beneficiary_names_captured: string;
  book_no: string;
  folio_no: string;
  balance_to_date: string;
  rows_with_incomplete_data: number;
  remarks_for_unclear_handwriting: string;
}

export interface EstateQualityCheckReportRow {
  estate_file_id: string;
  estate_file_no: string;
  masters_number: string | null;
  estate_of_late: string;
  quality_check_status: string;
  checked_by: string;
  check_date: string;
  missing_mandatory_fields: number;
  scan_quality_result: string;
  unclear_handwriting_remarks: boolean;
  correction_reason: string;
  correction_status: string;
  action_required: string;
}

export interface EstateVerificationReportRow {
  estate_file_id: string;
  estate_file_no: string;
  masters_number: string | null;
  estate_of_late: string;
  verification_status: string;
  sent_for_verification_date: string | null;
  verified_by: string;
  verification_date: string;
  correction_reason: string;
  correction_status: string;
  mandatory_field_issues: number;
  scan_issues: number;
  action_required: string;
}

export interface EstateOfficerProductivityReportRow {
  officer_id: string;
  officer_name: string;
  role: string;
  office_or_region: string;
  files_captured: number;
  files_scanned: number;
  files_verified: number;
  files_returned_for_correction: number;
  outstanding_assigned_files: number;
  last_activity_date: string | null;
  average_files_captured_per_day: number;
  average_documents_scanned_per_day: number;
  rework_rate: number;
}

export interface EstatePhysicalTrackingReportRow {
  estate_file_id: string;
  estate_file_no: string;
  masters_number: string | null;
  estate_of_late: string;
  physical_file_location: string;
  box_number: string;
  shelf_number: string;
  registry_room: string;
  file_movement_status: string;
  officer_currently_handling_file: string;
  date_removed_from_registry: string | null;
  date_returned_to_registry: string | null;
  digitisation_status: string;
}

export interface EstateExceptionReportRow {
  exception_type: string;
  severity: 'High' | 'Medium' | 'Low' | string;
  estate_file_id: string;
  estate_file_no: string;
  masters_number: string | null;
  estate_of_late: string;
  office_or_region: string;
  assigned_officer: string;
  detected_date: string | null;
  days_open: number;
  current_status: string;
  action_required: string;
  remarks: string;
}

export interface EstateReportListResponse<T> {
  summary?: Record<string, number | string>;
  items: T[];
  total: number;
}

export interface EstateDigitisationSummary {
  file: EstateFileStatusReportRow;
  sections: Record<string, unknown>;
  exceptions: EstateExceptionReportRow[];
  activity_timeline: Array<{
    id: string;
    action: string;
    resource_type: string | null;
    created_at: string;
    metadata: Record<string, unknown> | null;
  }>;
}

export interface EnsureFolderPathResponse {
  folder: Folder;
  path: Folder[];
}

export interface FileRecord {
  id: string;
  name: string;
  mime_type: string;
  size_bytes: number;
  hash_sha256?: string;
  folder_id: string;
  uploaded_by: string;
  current_version_id: string | null;
  created_at: string;
  updated_at: string;
  is_deleted: boolean;
  deleted_at: string | null;
  is_starred?: boolean;
  lifecycle_state?: string;
  retention_category_id?: string | null;
  version_retention_count?: number | null;
  version_retention_days?: number | null;
  barcode_value?: string | null;
  barcode_format?: string | null;
  barcode_detected_at?: string | null;
}

export type PermissionLevel = 'viewer' | 'commenter' | 'downloader' | 'contributor' | 'editor' | 'manager' | 'owner';

export interface ResourcePermission {
  id: string;
  subject_type: 'user' | 'group';
  subject_id: string;
  resource_type: 'workspace' | 'folder' | 'file';
  resource_id: string;
  permission_level: PermissionLevel;
  granted_by: string;
  created_at: string;
}

export interface Group {
  id: string;
  name: string;
  created_by_id: string;
  created_at: string;
}

export interface GroupMember {
  id: string;
  group_id: string;
  user_id: string;
  added_by_id: string;
  created_at: string;
  email?: string | null;
  display_name?: string | null;
}

export interface MetadataField {
  id: string;
  name: string;
  field_type: 'text' | 'date' | 'select' | 'number' | 'bool';
  is_required: boolean;
  workspace_id: string | null;
  validation_rules: Record<string, unknown> | null;
  created_at: string;
}

export interface MetadataValue {
  id: string;
  file_id: string;
  field_id: string;
  value: string | number | boolean | Record<string, unknown> | null;
}

export interface Tag {
  id: string;
  name: string;
  created_at: string;
}

export interface RetentionCategory {
  id: string;
  name: string;
  retention_days: number;
  disposal_action: 'archive' | 'delete' | 'review';
  workspace_id: string | null;
  created_at: string;
}

export interface LegalHold {
  id: string;
  file_id: string;
  reason: string;
  placed_by_id: string;
  placed_at: string;
  released_at: string | null;
}

export interface UploadRequest {
  id: string;
  title: string | null;
  folder_id: string;
  created_by_id: string;
  expires_at: string | null;
  max_uses: number | null;
  use_count: number;
  is_active: boolean;
  created_at: string;
  disabled_at: string | null;
  token?: string | null;
  upload_url?: string | null;
}

export interface IndexingJob {
  id: string;
  file_id: string;
  file_version_id: string;
  job_type: string;
  status: 'queued' | 'running' | 'completed' | 'failed';
  error_message: string | null;
  extracted_text: string | null;
  created_by_id: string;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
}

export interface SavedSearch {
  id: string;
  name: string;
  query: string;
  filters: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface Comment {
  id: string;
  file_id: string;
  author_id: string;
  body: string;
  created_at: string;
  updated_at: string;
}

export interface Notification {
  id: string;
  user_id: string;
  actor_id: string | null;
  type: string;
  resource_type: string;
  resource_id: string;
  message: string;
  is_read: boolean;
  created_at: string;
  read_at: string | null;
}

export interface ActivityItem {
  id: string;
  type: string;
  actor_id: string | null;
  resource_type: string;
  resource_id: string;
  message: string;
  created_at: string;
  metadata: Record<string, unknown> | null;
}

export interface LifecycleInfo {
  file_id: string;
  lifecycle_state: string;
  retention_category_id: string | null;
  version_retention_count: number | null;
  version_retention_days: number | null;
  current_version_id: string | null;
}

export interface QuarantineItem {
  version_id: string;
  file_id: string;
  file_name: string;
  scan_status: string;
  scan_at: string | null;
  reason: string | null;
}

export interface DataProtectionPolicy {
  id: string;
  resource_type: string;
  resource_id: string;
  downloads_disabled: boolean;
  previews_disabled: boolean;
  reason: string | null;
  created_by_id: string;
  created_at: string;
  updated_at: string;
}

export interface DispositionRecord {
  id: string;
  file_id: string;
  retention_category_id: string;
  status: 'queued' | 'approved' | 'rejected' | 'completed';
  action: 'archive' | 'delete' | 'review' | 'destroy' | 'dispose' | string;
  reason: string | null;
  requested_by_id: string | null;
  approved_by_id: string | null;
  rejected_by_id: string | null;
  completed_by_id: string | null;
  certificate: Record<string, unknown> | null;
  created_at: string;
  updated_at: string;
  approved_at: string | null;
  rejected_at: string | null;
  completed_at: string | null;
}

export interface BarcodeInfo {
  file_id: string;
  barcode_value: string;
  barcode_format: string;
  barcode_detected_at: string | null;
  qr_svg: string;
}

export interface SharedFileRecord extends FileRecord {
  resource_type: 'file';
  permission_level: PermissionLevel;
  shared_by: string;
  shared_at: string;
}

export interface SharedFolderRecord extends Folder {
  resource_type: 'folder';
  permission_level: PermissionLevel;
  shared_by: string;
  shared_at: string;
}

export type SharedItemRecord = SharedFileRecord | SharedFolderRecord;

export interface FileVersion {
  id: string;
  file_id: string;
  version_number: number;
  storage_key: string;
  size_bytes: number;
  hash_sha256: string;
  created_at: string;
  created_by_id: string;
  created_by_email?: string | null;
  created_by_display_name?: string | null;
  change_note: string | null;
  is_current?: boolean;
  restored_from_version_id?: string | null;
}

export interface AuditEntry {
  id: string;
  user_id: string | null;
  user_display_name?: string | null;
  user_email?: string | null;
  user_label?: string | null;
  action: string;
  resource_type: string | null;
  resource_id: string | null;
  resource_label?: string | null;
  ip_address: string | null;
  user_agent?: string | null;
  created_at: string;
  metadata: Record<string, unknown> | null;
}

export interface AuditListResponse {
  items: AuditEntry[];
  total: number;
  offset: number;
  limit: number;
}

export interface AuthTokens {
  access_token: string;
  token_type: string;
  password_change_required?: boolean;
  account_email?: string | null;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}
