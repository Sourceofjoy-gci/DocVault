import axios, { AxiosError, AxiosResponse, InternalAxiosRequestConfig } from 'axios';
import type { EstateReportFilters } from '../types';
import { authTokenStore } from './authTokenStore';

declare module 'axios' {
  export interface AxiosRequestConfig {
    skipAuthRedirect?: boolean;
  }

  export interface InternalAxiosRequestConfig {
    skipAuthRedirect?: boolean;
  }
}

const API_URL = (import.meta as { env: { VITE_API_URL?: string } }).env.VITE_API_URL || '';

export const api = axios.create({
  baseURL: API_URL,
  withCredentials: true,
  headers: { 'Content-Type': 'application/json' },
});

api.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const token = authTokenStore.get();
  if (token && config.headers) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

export function shouldRedirectOnUnauthorized(error: {
  response?: { status?: number };
  config?: { url?: string; skipAuthRedirect?: boolean };
}) {
  const expectedUnauthorizedEndpoints = [
    '/api/v1/auth/login',
    '/api/v1/auth/refresh',
    '/api/v1/auth/change-password',
  ];
  const isExpected = expectedUnauthorizedEndpoints.some((endpoint) => error.config?.url?.endsWith(endpoint));
  return error.response?.status === 401 && !error.config?.skipAuthRedirect && !isExpected;
}

api.interceptors.response.use(
  (response: AxiosResponse) => response,
  (error: AxiosError) => {
    if (shouldRedirectOnUnauthorized(error)) {
      authTokenStore.clear();
      window.location.href = '/login';
    }
    return Promise.reject(error);
  }
);

export const authApi = {
  register: (email: string, password: string, displayName: string) =>
    api.post('/api/v1/auth/register', { email, password, display_name: displayName }),
  login: (email: string, password: string) =>
    api.post('/api/v1/auth/login', { email, password }),
  refresh: () => api.post('/api/v1/auth/refresh'),
  changePassword: (currentPassword: string, newPassword: string) =>
    api.post('/api/v1/auth/change-password', {
      current_password: currentPassword,
      new_password: newPassword,
    }),
  logout: () => api.post('/api/v1/auth/logout'),
  me: () => api.get('/api/v1/auth/me'),
};

export const usersApi = {
  list: () => api.get('/api/v1/users'),
  search: (q = '', limit = 20) => api.get('/api/v1/users/search', { params: { q, limit } }),
  create: (data: { email: string; password: string; display_name?: string; role_slugs?: string[] }) =>
    api.post('/api/v1/users', data),
  update: (id: string, data: { email?: string; display_name?: string; is_active?: boolean }) =>
    api.patch(`/api/v1/users/${id}`, data),
  resetPassword: (id: string, data: { new_password: string }) =>
    api.post(`/api/v1/users/${id}/reset-password`, data),
  deactivate: (id: string) => api.delete(`/api/v1/users/${id}`),
  permanentDelete: (id: string) => api.delete(`/api/v1/users/${id}/permanent`),
  adminSummary: () => api.get('/api/v1/users/admin-summary'),
};

export const rbacApi = {
  roles: () => api.get('/api/v1/rbac/roles'),
  stations: () => api.get('/api/v1/rbac/stations'),
  permissions: () => api.get('/api/v1/rbac/permissions'),
  current: () => api.get('/api/v1/rbac/me'),
  check: (permissionKey: string) => api.get('/api/v1/rbac/check', { params: { permission_key: permissionKey } }),
  assignRole: (userId: string, roleSlug: string) =>
    api.post(`/api/v1/rbac/users/${userId}/roles`, { role_slug: roleSlug }),
  removeRole: (userId: string, roleSlug: string) =>
    api.delete(`/api/v1/rbac/users/${userId}/roles/${roleSlug}`),
  replaceUserStations: (userId: string, stationIds: string[]) =>
    api.put(`/api/v1/rbac/users/${userId}/stations`, { station_ids: stationIds }),
  matrix: () => api.get('/api/v1/rbac/matrix'),
  updateRolePermissions: (roleSlug: string, permissionKeys: string[]) =>
    api.patch(`/api/v1/rbac/roles/${roleSlug}/permissions`, { permission_keys: permissionKeys }),
  exportAccessControlReport: () =>
    api.get('/api/v1/rbac/access-control-report.csv', { responseType: 'blob' }),
};

export const workspacesApi = {
  list: () => api.get('/api/v1/workspaces'),
  get: (id: string) => api.get(`/api/v1/workspaces/${id}`),
  create: (data: { name: string; type: string }) => api.post('/api/v1/workspaces', data),
  update: (id: string, data: { name: string }) => api.patch(`/api/v1/workspaces/${id}`, data),
  delete: (id: string) => api.delete(`/api/v1/workspaces/${id}`),
};

export const estateFilesApi = {
  list: (params?: { workspace_id?: string; q?: string; limit?: number }) =>
    api.get('/api/v1/estate-files', { params }),
  create: (data: import('../types').EstateFileCreatePayload) =>
    api.post('/api/v1/estate-files', data),
  get: (id: string) => api.get(`/api/v1/estate-files/${id}`),
  update: (id: string, data: {
    estate_file_no?: string;
    deceased_first_names?: string;
    deceased_surname?: string;
    masters_number?: string | null;
    digitisation_status?: string;
    metadata?: Record<string, unknown>;
  }) => api.patch(`/api/v1/estate-files/${id}`, data),
};

export const foldersApi = {
  get: (id: string) => api.get(`/api/v1/folders/${id}`),
  contents: (id: string, page = 1, pageSize = 50) =>
    api.get(`/api/v1/folders/${id}/contents`, {
      params: { skip: (page - 1) * pageSize, limit: pageSize },
    }),
  roots: (workspaceId: string, page = 1, pageSize = 50) =>
    api.get('/api/v1/folders', {
      params: { workspace_id: workspaceId, skip: (page - 1) * pageSize, limit: pageSize },
    }),
  tree: (id: string) => api.get(`/api/v1/folders/${id}/tree`),
  breadcrumb: (id: string) => api.get(`/api/v1/folders/${id}/breadcrumb`),
  create: (data: { name: string; workspace_id: string; parent_id?: string }) =>
    api.post('/api/v1/folders', data),
  ensurePath: (data: { workspace_id: string; parent_id?: string; path: string[] }) =>
    api.post('/api/v1/folders/ensure-path', data),
  update: (id: string, data: { name: string }) => api.patch(`/api/v1/folders/${id}`, data),
  move: (id: string, data: { new_parent_id: string | null }) => api.post(`/api/v1/folders/${id}/move`, data),
  transferOwnership: (id: string, newOwnerId: string) =>
    api.post(`/api/v1/folders/${id}/transfer-ownership`, { new_owner_id: newOwnerId }),
  delete: (id: string) => api.delete(`/api/v1/folders/${id}`),
  restore: (id: string) => api.post(`/api/v1/folders/${id}/restore`),
  trash: () => api.get('/api/v1/folders/trash'),
  permanentDelete: (id: string) => api.delete(`/api/v1/folders/${id}/permanent`),
};

export const filesApi = {
  upload: (
    folderId: string,
    file: File,
    onProgress?: (pct: number) => void,
    zipMode: 'keep' | 'extract' = 'keep',
    metadataValues?: Record<string, unknown>
  ) => {
    const form = new FormData();
    form.append('file', file);
    form.append('folder_id', folderId);
    form.append('zip_mode', zipMode);
    if (metadataValues && Object.keys(metadataValues).length > 0) {
      form.append('metadata_values', JSON.stringify(metadataValues));
    }
    return api.post('/api/v1/files/upload', form, {
      headers: { 'Content-Type': 'multipart/form-data' },
      onUploadProgress: (e) => onProgress?.(Math.round((e.loaded * 100) / (e.total ?? e.loaded))),
    });
  },
  download: (id: string) => api.get(`/api/v1/files/${id}`, { responseType: 'blob' }),
  info: (id: string) => api.get(`/api/v1/files/${id}/info`),
  update: (id: string, data: { name: string }) => api.patch(`/api/v1/files/${id}`, data),
  move: (id: string, data: { folder_id: string }) => api.post(`/api/v1/files/${id}/move`, data),
  transferOwnership: (id: string, newOwnerId: string) =>
    api.post(`/api/v1/files/${id}/transfer-ownership`, { new_owner_id: newOwnerId }),
  delete: (id: string) => api.delete(`/api/v1/files/${id}`),
  restore: (id: string) => api.post(`/api/v1/files/${id}/restore`),
  permanentDelete: (id: string) => api.delete(`/api/v1/files/${id}/permanent`),
  preview: (id: string) => api.get(`/api/v1/files/${id}/preview`),
  previewContent: (id: string) => api.get(`/api/v1/files/${id}/preview/content`, { responseType: 'blob' }),
  previewUrl: (id: string) => `${API_URL}/api/v1/files/${id}/preview`,
  versions: (id: string) => api.get(`/api/v1/files/${id}/versions`),
  restoreVersion: (id: string, versionId: string) =>
    api.post(`/api/v1/files/${id}/restore/${versionId}`),
  trash: () => api.get('/api/v1/files/trash'),
  sharedWithMe: () => api.get('/api/v1/files/shared-with-me'),
  starred: () => api.get('/api/v1/files/starred'),
  star: (id: string) => api.post(`/api/v1/files/${id}/star`),
  unstar: (id: string) => api.delete(`/api/v1/files/${id}/star`),
};

export const uploadsApi = {
  createSession: (data: {
    file_name: string;
    mime_type: string;
    size_bytes: number;
    folder_id: string;
    total_chunks: number;
    chunk_size: number;
    metadata_values?: Record<string, unknown>;
  }) => api.post('/api/v1/uploads/sessions', data),
  getSession: (id: string) => api.get(`/api/v1/uploads/sessions/${id}`),
  uploadChunk: (sessionId: string, chunkIndex: number, chunk: Blob) => {
    const form = new FormData();
    form.append('chunk', chunk, `chunk-${chunkIndex}`);
    return api.post(`/api/v1/uploads/sessions/${sessionId}/chunks/${chunkIndex}`, form, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
  },
  complete: (id: string) => api.post(`/api/v1/uploads/sessions/${id}/complete`),
};

export const uploadRequestsApi = {
  list: (folderId?: string) =>
    api.get('/api/v1/upload-requests', { params: folderId ? { folder_id: folderId } : {} }),
  create: (data: { folder_id: string; title?: string; expires_at?: string; max_uses?: number }) =>
    api.post('/api/v1/upload-requests', data),
  disable: (id: string) => api.delete(`/api/v1/upload-requests/${id}`),
  publicInfo: (token: string) => api.get(`/api/v1/upload-requests/public/${token}`),
  publicUpload: (token: string, file: File, onProgress?: (pct: number) => void) => {
    const form = new FormData();
    form.append('file', file);
    return api.post(`/api/v1/upload-requests/public/${token}/upload`, form, {
      headers: { 'Content-Type': 'multipart/form-data' },
      onUploadProgress: (e) => onProgress?.(Math.round((e.loaded * 100) / (e.total ?? e.loaded))),
    });
  },
};

export const commentsApi = {
  list: (fileId: string) => api.get(`/api/v1/comments/files/${fileId}`),
  create: (fileId: string, body: string) => api.post(`/api/v1/comments/files/${fileId}`, { body }),
};

export const notificationsApi = {
  list: () => api.get('/api/v1/notifications'),
  markRead: (id: string) => api.patch(`/api/v1/notifications/${id}/read`),
};

export const activityApi = {
  file: (fileId: string) => api.get(`/api/v1/activity/files/${fileId}`),
};

export const lifecycleApi = {
  get: (fileId: string) => api.get(`/api/v1/lifecycle/files/${fileId}`),
  updateState: (fileId: string, state: string) =>
    api.patch(`/api/v1/lifecycle/files/${fileId}/state`, { state }),
  updateRetention: (
    fileId: string,
    data: { retention_category_id?: string | null; version_retention_count?: number | null; version_retention_days?: number | null }
  ) => api.patch(`/api/v1/lifecycle/files/${fileId}/retention`, data),
  pruneVersions: (fileId: string) => api.post(`/api/v1/lifecycle/files/${fileId}/prune-versions`),
};

export const securityApi = {
  quarantine: () => api.get('/api/v1/security/quarantine'),
  release: (versionId: string) => api.post(`/api/v1/security/versions/${versionId}/release`),
  deleteQuarantined: (versionId: string) => api.delete(`/api/v1/security/versions/${versionId}`),
};

export const auditApi = {
  list: (params: {
    user_id?: string;
    action?: string;
    resource_type?: string;
    resource_id?: string;
    date_from?: string;
    date_to?: string;
    offset?: number;
    limit?: number;
  }) => api.get('/api/v1/audit', { params }),
  exportCsv: (params: {
    user_id?: string;
    action?: string;
    resource_type?: string;
    resource_id?: string;
    date_from?: string;
    date_to?: string;
  }) => api.get('/api/v1/audit/export.csv', { params, responseType: 'blob' }),
};

export const dataProtectionApi = {
  getFilePolicy: (fileId: string) => api.get(`/api/v1/data-protection/files/${fileId}/policy`),
  upsertFilePolicy: (
    fileId: string,
    data: { downloads_disabled: boolean; previews_disabled: boolean; reason?: string | null }
  ) => api.put(`/api/v1/data-protection/files/${fileId}/policy`, data),
};

export const dispositionApi = {
  generate: () => api.post('/api/v1/disposition/generate'),
  queue: () => api.get('/api/v1/disposition/queue'),
  approve: (id: string, reason?: string | null) =>
    api.post(`/api/v1/disposition/${id}/approve`, { reason: reason || null }),
  reject: (id: string, reason?: string | null) =>
    api.post(`/api/v1/disposition/${id}/reject`, { reason: reason || null }),
  complete: (id: string, action: string, reason?: string | null) =>
    api.post(`/api/v1/disposition/${id}/complete`, { action, reason: reason || null }),
  certificate: (id: string) => api.get(`/api/v1/disposition/${id}/certificate`),
};

export const barcodeApi = {
  get: (fileId: string) => api.get(`/api/v1/files/${fileId}/barcode`),
  assign: (fileId: string, data: { value: string; format: string }) =>
    api.post(`/api/v1/files/${fileId}/barcode`, data),
  lookup: (value: string) => api.get(`/api/v1/files/barcode/${encodeURIComponent(value)}`),
};

export const storageApi = {
  summary: (workspaceId?: string) =>
    api.get('/api/v1/storage/summary', { params: workspaceId ? { workspace_id: workspaceId } : {} }),
  quotas: () => api.get('/api/v1/storage/quotas'),
  createQuota: (data: { scope_type: string; scope_id?: string | null; limit_bytes: number }) =>
    api.post('/api/v1/storage/quotas', data),
  updateQuota: (id: string, limitBytes: number) =>
    api.patch(`/api/v1/storage/quotas/${id}`, { limit_bytes: limitBytes }),
  deleteQuota: (id: string) => api.delete(`/api/v1/storage/quotas/${id}`),
};

export const reportsApi = {
  usage: () => api.get('/api/v1/reports/usage'),
  sharing: () => api.get('/api/v1/reports/sharing'),
  audit: () => api.get('/api/v1/reports/audit'),
  retention: () => api.get('/api/v1/reports/retention'),
  search: () => api.get('/api/v1/reports/search'),
  storage: () => api.get('/api/v1/reports/storage'),
  userActivity: () => api.get('/api/v1/reports/user-activity'),
  exportCsv: (report = 'usage') => api.get('/api/v1/reports/export.csv', { params: { report }, responseType: 'blob' }),
  estateDashboard: () => api.get('/api/v1/reports/estate/dashboard'),
  estateFileStatus: (params?: EstateReportFilters) => api.get('/api/v1/reports/estate/file-status', { params }),
  estateScannedDocuments: () => api.get('/api/v1/reports/estate/scanned-documents'),
  estateDocumentIndex: () => api.get('/api/v1/reports/estate/document-index'),
  estateBeneficiaryRegister: () => api.get('/api/v1/reports/estate/beneficiary-register'),
  estateQualityCheck: () => api.get('/api/v1/reports/estate/quality-check'),
  estateVerification: () => api.get('/api/v1/reports/estate/verification'),
  estateOfficerProductivity: () => api.get('/api/v1/reports/estate/officer-productivity'),
  estatePhysicalTracking: () => api.get('/api/v1/reports/estate/physical-file-tracking'),
  estateExceptions: () => api.get('/api/v1/reports/estate/exceptions'),
  estateDigitisationSummary: (estateFileId: string) =>
    api.get(`/api/v1/reports/estate/files/${estateFileId}/digitisation-summary`),
  estateExportCsv: (report = 'file-status') =>
    api.get('/api/v1/reports/estate/export.csv', { params: { report }, responseType: 'blob' }),
};

export const systemApi = {
  health: () => api.get('/api/v1/system/health'),
};

export const apiTokensApi = {
  list: () => api.get('/api/v1/api-tokens'),
  create: (data: { name: string; scopes: string[]; expires_at?: string | null }) =>
    api.post('/api/v1/api-tokens', data),
  revoke: (id: string) => api.delete(`/api/v1/api-tokens/${id}`),
};

export const webhooksApi = {
  list: () => api.get('/api/v1/webhooks'),
  create: (data: { url: string; events: string[]; secret?: string | null }) =>
    api.post('/api/v1/webhooks', data),
  update: (id: string, data: { url?: string; events?: string[]; secret?: string | null; is_active?: boolean }) =>
    api.patch(`/api/v1/webhooks/${id}`, data),
  delete: (id: string) => api.delete(`/api/v1/webhooks/${id}`),
  test: (id: string) => api.post(`/api/v1/webhooks/${id}/test`),
  deliveries: (id: string) => api.get(`/api/v1/webhooks/${id}/deliveries`),
  retry: (deliveryId: string) => api.post(`/api/v1/webhooks/deliveries/${deliveryId}/retry`),
};

export const importExportApi = {
  createImport: (data: { workspace_id: string; source_uri: string }) =>
    api.post('/api/v1/imports/jobs', data),
  getImport: (id: string) => api.get(`/api/v1/imports/jobs/${id}`),
  createExport: (data: { workspace_id: string; format: string }) =>
    api.post('/api/v1/exports/jobs', data),
  getExport: (id: string) => api.get(`/api/v1/exports/jobs/${id}`),
  downloadExport: (id: string) => api.get(`/api/v1/exports/jobs/${id}/download`, { responseType: 'blob' }),
};

export const backupsApi = {
  jobs: () => api.get('/api/v1/backups/jobs'),
  create: (data: { label?: string | null; include_minio: boolean }) =>
    api.post('/api/v1/backups/jobs', data),
  get: (id: string) => api.get(`/api/v1/backups/jobs/${id}`),
  restore: (id: string, data: { dry_run: boolean; target: string }) =>
    api.post(`/api/v1/backups/jobs/${id}/restore`, data),
};

export const syncApi = {
  devices: () => api.get('/api/v1/sync/devices'),
  registerDevice: (data: {
    name: string;
    platform: string;
    selective_sync: Record<string, unknown>;
    bandwidth_preference: string;
    offline_enabled: boolean;
  }) => api.post('/api/v1/sync/devices', data),
  updateDevice: (id: string, data: { selective_sync?: Record<string, unknown>; bandwidth_preference?: string; offline_enabled?: boolean }) =>
    api.patch(`/api/v1/sync/devices/${id}`, data),
  revokeDevice: (id: string) => api.delete(`/api/v1/sync/devices/${id}`),
  changes: (sinceRevision = 0) => api.get('/api/v1/sync/changes', { params: { since_revision: sinceRevision } }),
};

export const indexingApi = {
  jobs: (fileId?: string) =>
    api.get('/api/v1/indexing/jobs', { params: fileId ? { file_id: fileId } : {} }),
  createOcrJob: (fileId: string) => api.post(`/api/v1/indexing/files/${fileId}/ocr`),
};

export const permissionsApi = {
  list: (resourceType: 'workspace' | 'folder' | 'file', resourceId: string) =>
    api.get(`/api/v1/permissions/${resourceType}/${resourceId}`),
  grant: (data: {
    subject_type: 'user' | 'group';
    subject_id: string;
    resource_type: 'workspace' | 'folder' | 'file';
    resource_id: string;
    permission_level: string;
  }) => api.post('/api/v1/permissions', data),
  revoke: (permissionId: string) => api.delete(`/api/v1/permissions/${permissionId}`),
  groups: () => api.get('/api/v1/permissions/groups'),
  createGroup: (name: string) => api.post('/api/v1/permissions/groups', { name }),
  addGroupMember: (groupId: string, userId: string) =>
    api.post(`/api/v1/permissions/groups/${groupId}/members`, { user_id: userId }),
  groupMembers: (groupId: string) => api.get(`/api/v1/permissions/groups/${groupId}/members`),
  removeGroupMember: (groupId: string, userId: string) =>
    api.delete(`/api/v1/permissions/groups/${groupId}/members/${userId}`),
  deleteGroup: (groupId: string) => api.delete(`/api/v1/permissions/groups/${groupId}`),
};

export const metadataApi = {
  fields: (workspaceId?: string) =>
    api.get('/api/v1/metadata', { params: workspaceId ? { workspace_id: workspaceId } : {} }),
  createField: (data: {
    name: string;
    field_type: string;
    is_required: boolean;
    workspace_id?: string;
    validation_rules?: Record<string, unknown> | null;
  }) => api.post('/api/v1/metadata', data),
  updateField: (id: string, data: { name?: string; is_required?: boolean; validation_rules?: Record<string, unknown> | null }) =>
    api.patch(`/api/v1/metadata/${id}`, data),
  deleteField: (id: string) => api.delete(`/api/v1/metadata/${id}`),
  fileValues: (fileId: string) => api.get(`/api/v1/metadata/files/${fileId}`),
  setValue: (data: { file_id: string; field_id: string; value: unknown }) =>
    api.post('/api/v1/metadata/values', data),
  deleteValue: (id: string) => api.delete(`/api/v1/metadata/values/${id}`),
};

export const tagsApi = {
  list: () => api.get('/api/v1/tags'),
  create: (name: string) => api.post('/api/v1/tags', null, { params: { name } }),
  fileTags: (fileId: string) => api.get(`/api/v1/tags/files/${fileId}`),
  addToFile: (fileId: string, tagName: string) =>
    api.post(`/api/v1/tags/files/${fileId}`, { file_id: fileId, tag_name: tagName }),
  removeFromFile: (fileId: string, tagId: string) => api.delete(`/api/v1/tags/files/${fileId}/${tagId}`),
};

export const governanceApi = {
  retention: (workspaceId?: string) =>
    api.get('/api/v1/governance/retention', { params: workspaceId ? { workspace_id: workspaceId } : {} }),
  createRetention: (data: { name: string; retention_days: number; disposal_action: string; workspace_id?: string }) =>
    api.post('/api/v1/governance/retention', data),
  updateRetention: (id: string, data: { name?: string; retention_days?: number; disposal_action?: string }) =>
    api.patch(`/api/v1/governance/retention/${id}`, data),
  deleteRetention: (id: string) => api.delete(`/api/v1/governance/retention/${id}`),
  legalHolds: (fileId?: string) =>
    api.get('/api/v1/governance/legal-holds', { params: fileId ? { file_id: fileId } : {} }),
  fileLegalHolds: (fileId: string) => api.get(`/api/v1/governance/files/${fileId}/legal-holds`),
  placeLegalHold: (fileId: string, reason: string) =>
    api.post('/api/v1/governance/legal-holds', { file_id: fileId, reason }),
  releaseLegalHold: (holdId: string) => api.delete(`/api/v1/governance/legal-holds/${holdId}`),
};

export interface SearchParams {
  q?: string;
  type?: string;
  owner?: string;
  workspace?: string;
  folder?: string;
  tags?: string;
  size_min?: number;
  size_max?: number;
  date_from?: string;
  date_to?: string;
  page?: number;
  size?: number;
  sort?: string;
}

export const searchApi = {
  search: (params: SearchParams) => api.get('/api/v1/search', { params }),
  saved: () => api.get('/api/v1/search/saved'),
  createSaved: (data: { name: string; query: string; filters: Record<string, unknown> }) =>
    api.post('/api/v1/search/saved', data),
  updateSaved: (id: string, data: { name?: string; query?: string; filters?: Record<string, unknown> }) =>
    api.patch(`/api/v1/search/saved/${id}`, data),
  deleteSaved: (id: string) => api.delete(`/api/v1/search/saved/${id}`),
};

export default api;
