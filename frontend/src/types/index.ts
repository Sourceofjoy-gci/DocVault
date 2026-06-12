export interface User {
  id: string;
  email: string;
  display_name: string;
  role: 'admin' | 'editor' | 'viewer';
  is_active: boolean;
}

export interface AdminUserSummary {
  total: number;
  active: number;
  inactive: number;
  admins: number;
  editors: number;
  viewers: number;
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
  created_at: string;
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
  permission_level: PermissionLevel;
  shared_by: string;
  shared_at: string;
}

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
  action: string;
  resource_type: string | null;
  resource_id: string | null;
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
  refresh_token: string;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}
