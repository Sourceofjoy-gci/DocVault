import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { workspacesApi, foldersApi, filesApi, uploadsApi } from '../api/client';
import type { EnsureFolderPathResponse, Folder, FileRecord, Workspace } from '../types';

const CHUNKED_UPLOAD_THRESHOLD_BYTES = 10 * 1024 * 1024;
const CHUNK_SIZE_BYTES = 5 * 1024 * 1024;

function mapFolderItem(item: any): Folder {
  return {
    id: item.id,
    name: item.name,
    parent_id: item.parent_id,
    workspace_id: item.workspace_id,
    created_by_id: item.created_by_id,
    created_at: item.created_at,
    updated_at: item.updated_at,
    is_deleted: item.is_deleted,
    deleted_at: item.deleted_at,
  };
}

// ─── Workspaces ───────────────────────────────────────────────────────────────

export function useWorkspaces() {
  return useQuery({
    queryKey: ['workspaces'],
    queryFn: async (): Promise<Workspace[]> => {
      const res = await workspacesApi.list();
      return res.data;
    },
  });
}

// ─── Folders ─────────────────────────────────────────────────────────────────

export function useFolders(folderId: string | null) {
  return useQuery({
    queryKey: ['folders', folderId],
    queryFn: async (): Promise<Folder[]> => {
      if (!folderId) return [];
      const res = await foldersApi.contents(folderId);
      return res.data.items
        .filter((item: any) => item.type === 'folder')
        .map(mapFolderItem);
    },
    enabled: !!folderId,
  });
}

export function useFolder(folderId: string | null) {
  return useQuery({
    queryKey: ['folder', folderId],
    queryFn: async (): Promise<Folder | null> => {
      if (!folderId) return null;
      const res = await foldersApi.get(folderId);
      return res.data;
    },
    enabled: !!folderId,
  });
}

export function useWorkspaceRootContents(workspaces: Workspace[]) {
  const workspaceIds = workspaces.map((workspace) => workspace.id);
  return useQuery({
    queryKey: ['workspace-root-contents', workspaceIds.join('|')],
    queryFn: async (): Promise<{ folders: Folder[]; files: FileRecord[] }> => {
      if (workspaceIds.length === 0) return { folders: [], files: [] };
      const responses = await Promise.all(workspaceIds.map((id) => foldersApi.roots(id)));
      const folders = responses.flatMap((res) =>
        res.data.items
          .filter((item: any) => item.type === 'folder')
          .map(mapFolderItem)
      );
      return { folders, files: [] };
    },
    enabled: workspaceIds.length > 0,
  });
}

export function useFolderContents(folderId: string | null) {
  return useQuery({
    queryKey: ['folder-contents', folderId],
    queryFn: async (): Promise<{ folders: Folder[]; files: FileRecord[] }> => {
      if (!folderId) return { folders: [], files: [] };
      const res = await foldersApi.contents(folderId);
      const folders: Folder[] = res.data.items
        .filter((item: any) => item.type === 'folder')
        .map(mapFolderItem);
      const files: FileRecord[] = res.data.items
        .filter((item: any) => item.type === 'file')
        .map((item: any): FileRecord => ({
          id: item.id,
          name: item.name,
          mime_type: item.mime_type,
          size_bytes: item.size_bytes,
          hash_sha256: item.hash_sha256 || '',
          folder_id: folderId,
          uploaded_by: item.uploaded_by || '',
          current_version_id: item.current_version_id || null,
          created_at: item.created_at,
          updated_at: item.updated_at,
          is_deleted: item.is_deleted,
          deleted_at: item.deleted_at,
          is_starred: item.is_starred,
        }));
      return { folders, files };
    },
    enabled: !!folderId,
  });
}

export function useFolderBreadcrumb(folderId: string) {
  return useQuery({
    queryKey: ['breadcrumb', folderId],
    queryFn: async (): Promise<Folder[]> => {
      const res = await foldersApi.breadcrumb(folderId);
      return res.data;
    },
    enabled: !!folderId,
  });
}

// ─── Folder CRUD ──────────────────────────────────────────────────────────────

export function useCreateFolder() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (data: { name: string; workspace_id: string; parent_id?: string }) => {
      const res = await foldersApi.create(data);
      return res.data;
    },
    onSuccess: (_, variables) => {
      qc.invalidateQueries({ queryKey: ['folder-contents', variables.parent_id] });
      qc.invalidateQueries({ queryKey: ['workspace-root-contents'] });
      qc.invalidateQueries({ queryKey: ['folders'] });
    },
  });
}

export function useEnsureFolderPath() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (data: { workspace_id: string; parent_id?: string; path: string[] }): Promise<EnsureFolderPathResponse> => {
      const res = await foldersApi.ensurePath(data);
      return res.data;
    },
    onSuccess: (_, variables) => {
      qc.invalidateQueries({ queryKey: ['folder-contents', variables.parent_id] });
      qc.invalidateQueries({ queryKey: ['workspace-root-contents'] });
      qc.invalidateQueries({ queryKey: ['folders'] });
    },
  });
}

export function useRenameFolder() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, name }: { id: string; name: string }) => {
      await foldersApi.update(id, { name });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['folders'] });
      qc.invalidateQueries({ queryKey: ['folder-contents'] });
    },
  });
}

export function useMoveFolder() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, parent_id }: { id: string; parent_id: string | null }) => {
      await foldersApi.move(id, { new_parent_id: parent_id });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['folders'] });
      qc.invalidateQueries({ queryKey: ['folder-contents'] });
    },
  });
}

export function useDeleteFolder() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      await foldersApi.delete(id);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['folders'] });
      qc.invalidateQueries({ queryKey: ['folder-contents'] });
    },
  });
}

// ─── File Operations ─────────────────────────────────────────────────────────

export interface UploadProgress {
  id?: string;
  fileName: string;
  progress: number;
  status?: 'pending' | 'uploading' | 'complete' | 'failed';
  error?: string;
  file?: File;
  folderId?: string;
  zipMode?: 'keep' | 'extract';
  metadataValues?: Record<string, unknown>;
}

export function useUpload(folderId: string, onProgress?: (p: UploadProgress) => void) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({
      file,
      folderId: overrideFolderId,
      displayName,
      progressId,
      zipMode,
      metadataValues,
    }: { file: File; folderId?: string; displayName?: string; progressId?: string; zipMode?: 'keep' | 'extract'; metadataValues?: Record<string, unknown> }) => {
      const targetFolderId = overrideFolderId || folderId;
      const fileName = displayName || file.name;
      if (file.size > CHUNKED_UPLOAD_THRESHOLD_BYTES && zipMode !== 'extract') {
        const totalChunks = Math.ceil(file.size / CHUNK_SIZE_BYTES);
        const sessionResponse = await uploadsApi.createSession({
          file_name: file.name,
          mime_type: file.type || 'application/octet-stream',
          size_bytes: file.size,
          folder_id: targetFolderId,
          total_chunks: totalChunks,
          chunk_size: CHUNK_SIZE_BYTES,
          metadata_values: metadataValues,
        });
        const sessionId = sessionResponse.data.id;
        for (let index = 0; index < totalChunks; index += 1) {
          const start = index * CHUNK_SIZE_BYTES;
          const end = Math.min(start + CHUNK_SIZE_BYTES, file.size);
          await uploadsApi.uploadChunk(sessionId, index, file.slice(start, end));
          onProgress?.({
            id: progressId,
            fileName,
            progress: Math.round(((index + 1) / totalChunks) * 100),
            status: index + 1 >= totalChunks ? 'complete' : 'uploading',
          });
        }
        await uploadsApi.complete(sessionId);
      } else {
        await filesApi.upload(targetFolderId, file, (pct) => {
          onProgress?.({ id: progressId, fileName, progress: pct, status: pct >= 100 ? 'complete' : 'uploading' });
        }, zipMode || 'keep', metadataValues);
      }
    },
    onSuccess: (_, variables) => {
      const targetFolderId = variables.folderId || folderId;
      qc.invalidateQueries({ queryKey: ['folder-contents', targetFolderId] });
      qc.invalidateQueries({ queryKey: ['workspace-root-contents'] });
      qc.invalidateQueries({ queryKey: ['files'] });
    },
    onError: (error: any, { file, displayName, progressId }) => {
      onProgress?.({ id: progressId, fileName: displayName || file.name, progress: 0, status: 'failed', error: error?.message || 'Upload failed' });
    },
  });
}

export function useRenameFile() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, name }: { id: string; name: string }) => {
      await filesApi.update(id, { name });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['folder-contents'] });
    },
  });
}

export function useMoveFile() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, folder_id }: { id: string; folder_id: string }) => {
      await filesApi.move(id, { folder_id });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['folder-contents'] });
    },
  });
}

export function useDeleteFile() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      await filesApi.delete(id);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['folder-contents'] });
    },
  });
}

export function useDownloadFile() {
  return useMutation({
    mutationFn: async ({ id, name }: { id: string; name: string }) => {
      const res = await filesApi.download(id);
      const blob = new Blob([res.data]);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = name;
      a.click();
      URL.revokeObjectURL(url);
    },
  });
}

export function useStarFile(folderId: string | null) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      await filesApi.star(id);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['folder-contents', folderId] });
      qc.invalidateQueries({ queryKey: ['workspace-root-contents'] });
      qc.invalidateQueries({ queryKey: ['starred-files'] });
    },
  });
}

export function useUnstarFile(folderId: string | null) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      await filesApi.unstar(id);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['folder-contents', folderId] });
      qc.invalidateQueries({ queryKey: ['workspace-root-contents'] });
      qc.invalidateQueries({ queryKey: ['starred-files'] });
    },
  });
}
