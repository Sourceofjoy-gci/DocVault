import { useState, useCallback, useRef } from 'react';
import type { ChangeEvent } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import toast from 'react-hot-toast';
import { metadataApi } from '../api/client';
import { useAuth } from '../context/AuthContext';
import type { Folder, FileRecord, MetadataField, Workspace } from '../types';
import type { ContextMenuItem } from '../components/ContextMenu';
import type { UploadProgress } from '../hooks/useFiles';
import type { SortKey } from '../components/FileList';
import Breadcrumb from '../components/Breadcrumb';
import FolderTree from '../components/FolderTree';
import FileList from '../components/FileList';
import WorkspaceDirectory from '../components/WorkspaceDirectory';
import UploadDropzone from '../components/UploadDropzone';
import Toolbar from '../components/Toolbar';
import NewFolderModal from '../components/NewFolderModal';
import ContextMenu from '../components/ContextMenu';
import PreviewPane from '../components/PreviewPane';
import MoveDialog from '../components/MoveDialog';
import type { MoveTarget } from '../components/MoveDialog';
import ShareDialog from '../components/ShareDialog';
import type { ShareTarget } from '../components/ShareDialog';
import UploadRequestDialog from '../components/UploadRequestDialog';
import MobileMetadataSheet from '../components/MobileMetadataSheet';
import useMediaQuery from '../hooks/useMediaQuery';
import {
  useWorkspaces,
  useWorkspaceRootContents,
  useFolder,
  useFolderContents,
  useFolderBreadcrumb,
  useCreateFolder,
  useEnsureFolderPath,
  useMoveFolder,
  useRenameFolder,
  useDeleteFolder,
  useRenameFile,
  useMoveFile,
  useDeleteFile,
  useDownloadFile,
  useUpload,
  useStarFile,
  useUnstarFile,
} from '../hooks/useFiles';

function isZipFile(file: File) {
  return file.type === 'application/zip' || file.name.toLowerCase().endsWith('.zip');
}

export default function Files() {
  const { folderId } = useParams<{ folderId?: string }>();
  const navigate = useNavigate();
  const uploadInputRef = useRef<HTMLInputElement>(null);
  const cameraInputRef = useRef<HTMLInputElement>(null);
  const folderUploadInputRef = useRef<HTMLInputElement>(null);
  const isMobileViewport = useMediaQuery('(max-width: 700px)');
  const { user } = useAuth();

  const takeInputFiles = useCallback((event: ChangeEvent<HTMLInputElement>) => {
    const selectedFiles = Array.from(event.target.files || []);
    event.target.value = '';
    return selectedFiles;
  }, []);

  // ─── Data ──────────────────────────────────────────────────────────────────
  const { data: workspaces = [] } = useWorkspaces();
  const currentFolderId: string | null = folderId || null;
  const { data: contents, isLoading } = useFolderContents(currentFolderId);
  const { data: rootContents, isLoading: isRootLoading } = useWorkspaceRootContents(workspaces);
  const { data: currentFolder } = useFolder(currentFolderId);
  const { data: breadcrumb = [] } = useFolderBreadcrumb(currentFolderId || '');

  const activeContents = currentFolderId ? contents : rootContents;
  const folders: Folder[] = activeContents?.folders || [];
  const files: FileRecord[] = activeContents?.files || [];
  const rootFolders: Folder[] = rootContents?.folders || [];
  const activeWorkspaceId = currentFolder?.workspace_id || workspaces[0]?.id || '';
  const isSystemAdmin = user?.role === 'admin' || user?.role_slugs?.includes('system_administrator') || user?.permissions?.includes('settings.manage');

  // ─── UI State ───────────────────────────────────────────────────────────────
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [viewMode, setViewMode] = useState<'list' | 'grid'>('list');
  const [sortKey, setSortKey] = useState<SortKey>('name');
  const [showNewFolderModal, setShowNewFolderModal] = useState(false);
  const [previewFile, setPreviewFile] = useState<FileRecord | null>(null);
  const [moveTarget, setMoveTarget] = useState<MoveTarget | null>(null);
  const [shareTarget, setShareTarget] = useState<ShareTarget | null>(null);
  const [uploadRequestFolder, setUploadRequestFolder] = useState<Folder | null>(null);
  const [pendingMetadataUpload, setPendingMetadataUpload] = useState<{
    candidates: UploadCandidate[];
    fields: MetadataField[];
  } | null>(null);

  // Context menu state
  const [contextMenu, setContextMenu] = useState<{
    x: number; y: number;
    items: ContextMenuItem[];
    onRename?: () => void;
    onDelete?: () => void;
    onMove?: () => void;
    onDownload?: () => void;
    onOpen?: () => void;
  } | null>(null);

  // Upload progress state (elevated so it persists across re-renders)
  const [uploadProgress, setUploadProgress] = useState<UploadProgress[]>([]);

  type UploadCandidate = {
    file: File;
    folderId: string;
    displayName?: string;
    zipMode?: 'keep' | 'extract';
  };

  // Rename dialog state
  const [renamingItem, setRenamingItem] = useState<{ id: string; name: string; type: 'file' | 'folder' } | null>(null);
  const [renameValue, setRenameValue] = useState('');

  // ─── Mutations ──────────────────────────────────────────────────────────────
  const createFolder = useCreateFolder();
  const ensureFolderPath = useEnsureFolderPath();
  const moveFolder = useMoveFolder();
  const renameFolder = useRenameFolder();
  const deleteFolder = useDeleteFolder();
  const renameFile = useRenameFile();
  const moveFile = useMoveFile();
  const deleteFile = useDeleteFile();
  const downloadFile = useDownloadFile();
  const starFile = useStarFile(currentFolderId);
  const unstarFile = useUnstarFile(currentFolderId);

  const upload = useUpload(currentFolderId || '', (p) => {
    setUploadProgress(prev => {
      const idx = prev.findIndex(x =>
        (p.id && x.id === p.id) || (!p.id && x.fileName === p.fileName && x.status === 'uploading')
      );
      if (idx >= 0) {
        const next = [...prev];
        next[idx] = { ...next[idx], ...p };
        return next;
      }
      return [...prev, p];
    });
  });

  // ─── Handlers ──────────────────────────────────────────────────────────────
  const handleFolderClick = useCallback((folder: Folder) => {
    navigate(`/files/${folder.id}`);
  }, [navigate]);

  const handleFileClick = useCallback((file: FileRecord) => {
    setPreviewFile(file);
  }, []);

  const handleOpenWorkspace = useCallback((workspace: Workspace) => {
    const firstRoot = rootFolders.find((folder) => folder.workspace_id === workspace.id);
    if (firstRoot) {
      navigate(`/files/${firstRoot.id}`);
      return;
    }
    toast('This workspace has no active root folders yet');
  }, [navigate, rootFolders]);

  const handleToggleStar = useCallback(async (file: FileRecord, e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      if (file.is_starred) {
        await unstarFile.mutateAsync(file.id);
        toast.success('Removed from Starred');
      } else {
        await starFile.mutateAsync(file.id);
        toast.success('Added to Starred');
      }
    } catch {
      toast.error('Could not update Starred');
    }
  }, [starFile, unstarFile]);

  const resolveUploadFolder = useCallback(async () => {
    if (currentFolderId) return currentFolderId;
    if (!activeWorkspaceId) {
      toast.error('Create a workspace before uploading files');
      return null;
    }
    const existingUploads = folders.find(folder => folder.workspace_id === activeWorkspaceId && folder.name === 'Uploads');
    if (existingUploads) return existingUploads.id;
    const created = await createFolder.mutateAsync({ name: 'Uploads', workspace_id: activeWorkspaceId });
    toast.success('Created Uploads folder');
    return created.id;
  }, [activeWorkspaceId, createFolder, currentFolderId, folders]);

  const uploadCandidates = useCallback(async (candidates: UploadCandidate[], metadataValues?: Record<string, unknown>) => {
    const entries: UploadProgress[] = candidates.map((candidate, index) => ({
      id: `${Date.now()}-${index}-${candidate.displayName || candidate.file.name}`,
      fileName: candidate.displayName || candidate.file.name,
      file: candidate.file,
      folderId: candidate.folderId,
      zipMode: candidate.zipMode,
      metadataValues,
      progress: 0,
      status: 'pending',
    }));
    setUploadProgress(prev => [...prev, ...entries]);

    for (const entry of entries) {
      setUploadProgress(prev => prev.map(p => p.id === entry.id ? { ...p, status: 'uploading', error: undefined } : p));
      try {
        await upload.mutateAsync({
          file: entry.file!,
          folderId: entry.folderId,
          displayName: entry.fileName,
          progressId: entry.id,
          zipMode: entry.zipMode,
          metadataValues,
        });
        setUploadProgress(prev => prev.map(p => p.id === entry.id ? { ...p, progress: 100, status: 'complete', error: undefined } : p));
      } catch (error) {
        setUploadProgress(prev => prev.map(p => p.id === entry.id ? { ...p, status: 'failed', error: 'Upload failed' } : p));
      }
    }
  }, [upload]);

  const uploadOrCollectMetadata = useCallback(async (candidates: UploadCandidate[]) => {
    if (candidates.length === 0) return;
    if (!activeWorkspaceId) {
      await uploadCandidates(candidates);
      return;
    }

    try {
      const fieldsResponse = await metadataApi.fields(activeWorkspaceId);
      const requiredFields: MetadataField[] = (fieldsResponse.data || []).filter((field: MetadataField) => field.is_required);
      if (requiredFields.length > 0) {
        if (isMobileViewport) toast('Add required metadata before upload');
        setPendingMetadataUpload({ candidates, fields: requiredFields });
        return;
      }
    } catch {
      toast.error('Could not load required metadata');
      return;
    }

    await uploadCandidates(candidates);
  }, [activeWorkspaceId, isMobileViewport, uploadCandidates]);

  const uploadFiles = useCallback(async (files: File[], targetFolderId: string) => {
    await uploadOrCollectMetadata(files.map(file => ({
      file,
      folderId: targetFolderId,
      zipMode: isZipFile(file) && window.confirm(`Extract ${file.name} into folders?`) ? 'extract' : 'keep',
    })));
  }, [uploadOrCollectMetadata]);

  const handleUpload = useCallback(async (selectedFiles: File[]) => {
    const targetFolderId = await resolveUploadFolder();
    if (!targetFolderId) return;
    await uploadFiles(selectedFiles, targetFolderId);
  }, [resolveUploadFolder, uploadFiles]);

  const handleUploadDrop = useCallback(async (droppedFiles: File[], _onProgress: (p: UploadProgress) => void) => {
    const targetFolderId = await resolveUploadFolder();
    if (!targetFolderId) return;
    await uploadFiles(droppedFiles, targetFolderId);
  }, [resolveUploadFolder, uploadFiles]);

  const handleFolderUpload = useCallback(async (selectedFiles: File[]) => {
    const baseFolderId = await resolveUploadFolder();
    if (!baseFolderId || !activeWorkspaceId) return;

    const folderCache = new Map<string, string>();
    const candidates: UploadCandidate[] = [];

    for (const file of selectedFiles) {
      const relativePath = (file as File & { webkitRelativePath?: string }).webkitRelativePath || file.name;
      const parts = relativePath.split(/[\\/]+/).filter(Boolean);
      parts.pop();

      let targetFolderId = baseFolderId;
      if (parts.length > 0) {
        const cacheKey = `${baseFolderId}/${parts.join('/')}`;
        const cachedFolderId = folderCache.get(cacheKey);
        if (cachedFolderId) {
          targetFolderId = cachedFolderId;
        } else {
          const ensured = await ensureFolderPath.mutateAsync({
            workspace_id: activeWorkspaceId,
            parent_id: baseFolderId,
            path: parts,
          });
          targetFolderId = ensured.folder.id;
          folderCache.set(cacheKey, targetFolderId);
        }
      }

      candidates.push({
        file,
        folderId: targetFolderId,
        displayName: relativePath,
        zipMode: isZipFile(file) && window.confirm(`Extract ${relativePath} into folders?`) ? 'extract' : 'keep',
      });
    }

    await uploadOrCollectMetadata(candidates);
  }, [activeWorkspaceId, ensureFolderPath, resolveUploadFolder, uploadOrCollectMetadata]);

  const handleRetryUpload = useCallback(async (id: string) => {
    const entry = uploadProgress.find(p => p.id === id);
    if (!entry?.file || !entry.folderId) return;
    setUploadProgress(prev => prev.map(p => p.id === id ? { ...p, status: 'uploading', progress: 0, error: undefined } : p));
    try {
      await upload.mutateAsync({
        file: entry.file,
        folderId: entry.folderId,
        displayName: entry.fileName,
        progressId: entry.id,
        zipMode: entry.zipMode,
        metadataValues: entry.metadataValues,
      });
      setUploadProgress(prev => prev.map(p => p.id === id ? { ...p, status: 'complete', progress: 100, error: undefined } : p));
    } catch {
      setUploadProgress(prev => prev.map(p => p.id === id ? { ...p, status: 'failed', error: 'Upload failed' } : p));
    }
  }, [upload, uploadProgress]);

  const handleCreateFolder = async (name: string) => {
    if (!activeWorkspaceId) {
      toast.error('Create a workspace before adding folders');
      return;
    }
    await createFolder.mutateAsync({
      name,
      workspace_id: activeWorkspaceId,
      parent_id: currentFolderId || undefined,
    });
    toast.success('Folder created');
  };

  const handleMove = useCallback(async (destinationFolderId: string | null) => {
    if (!moveTarget) return;
    try {
      if (moveTarget.type === 'file') {
        if (!destinationFolderId) {
          toast.error('Choose a destination folder');
          return;
        }
        await moveFile.mutateAsync({ id: moveTarget.id, folder_id: destinationFolderId });
      } else {
        await moveFolder.mutateAsync({ id: moveTarget.id, parent_id: destinationFolderId });
      }
      toast.success('Item moved');
      setMoveTarget(null);
      setSelected(new Set());
    } catch {
      toast.error('Move failed');
    }
  }, [moveTarget, moveFile, moveFolder]);

  const handleContextMenu = useCallback((
    e: React.MouseEvent,
    folder?: Folder,
    file?: FileRecord,
  ) => {
    e.preventDefault();
    const items: ContextMenuItem[] = [];

    if (folder) {
      items.push(
        { label: 'Open', icon: '📁', onClick: () => handleFolderClick(folder) },
        { label: 'Share', icon: 'share', onClick: () => setShareTarget({ id: folder.id, name: folder.name, type: 'folder' }) },
        { label: 'Request upload', icon: 'upload', onClick: () => setUploadRequestFolder(folder) },
        { label: 'Rename', icon: '✏️', onClick: () => { setRenamingItem({ id: folder.id, name: folder.name, type: 'folder' }); setRenameValue(folder.name); } },
        { label: 'Move', icon: '→', onClick: () => setMoveTarget({ id: folder.id, name: folder.name, type: 'folder', workspace_id: folder.workspace_id }) },
        { label: 'Delete', icon: '🗑️', danger: true, onClick: async () => {
          await deleteFolder.mutateAsync(folder.id);
          toast.success('Folder deleted');
        }},
      );
    } else if (file) {
      items.push(
        { label: 'Open', icon: '📄', onClick: () => setPreviewFile(file) },
        { label: 'Download', icon: '⬇️', onClick: () => downloadFile.mutate({ id: file.id, name: file.name }) },
        { label: 'Share', icon: 'share', onClick: () => setShareTarget({ id: file.id, name: file.name, type: 'file' }) },
        { label: 'Rename', icon: '✏️', onClick: () => { setRenamingItem({ id: file.id, name: file.name, type: 'file' }); setRenameValue(file.name); } },
        { label: 'Move', icon: '→', onClick: () => setMoveTarget({ id: file.id, name: file.name, type: 'file' }) },
        { label: 'Delete', icon: '🗑️', danger: true, onClick: async () => {
          await deleteFile.mutateAsync(file.id);
          toast.success('File deleted');
        }},
      );
    }

    setContextMenu({ x: e.clientX, y: e.clientY, items });
  }, [handleFolderClick, deleteFolder, deleteFile, downloadFile]);

  const handleBulkDelete = async () => {
    const ids = Array.from(selected);
    for (const id of ids) {
      const isFolder = folders.some(f => f.id === id);
      if (isFolder) await deleteFolder.mutateAsync(id);
      else await deleteFile.mutateAsync(id);
    }
    toast.success(`${ids.length} item(s) deleted`);
    setSelected(new Set());
  };

  const handleBulkDownload = async () => {
    const ids = Array.from(selected);
    for (const id of ids) {
      const file = files.find(f => f.id === id);
      if (file) await downloadFile.mutateAsync({ id: file.id, name: file.name });
    }
    setSelected(new Set());
  };

  // ─── Render ─────────────────────────────────────────────────────────────────
  return (
    <div className="docuvault-files-shell">
      <aside className="docuvault-folder-tree">
        <FolderTree
          workspaces={workspaces}
          onFolderClick={handleFolderClick}
          currentFolderId={currentFolderId}
          isAdminView={isSystemAdmin}
        />
      </aside>

      <div className="docuvault-file-area">
        {currentFolderId && (
          <Breadcrumb
            folderId={currentFolderId}
            path={breadcrumb}
            onNavigate={(id) => navigate(id ? `/files/${id}` : '/files')}
          />
        )}

        {isSystemAdmin && !currentFolderId ? (
          <WorkspaceDirectory
            workspaces={workspaces}
            rootFolders={rootFolders}
            isLoading={isRootLoading}
            onOpenWorkspace={handleOpenWorkspace}
            onOpenFolder={handleFolderClick}
          />
        ) : (
          <>
            <Toolbar
              viewMode={viewMode}
              onViewModeChange={setViewMode}
              sort={sortKey}
              onSortChange={setSortKey}
              onNewFolder={() => setShowNewFolderModal(true)}
              onUpload={() => uploadInputRef.current?.click()}
              onCameraCapture={() => cameraInputRef.current?.click()}
              onFolderUpload={() => folderUploadInputRef.current?.click()}
              uploadDisabled={!currentFolderId && !activeWorkspaceId}
              selectedCount={selected.size}
              onBulkDelete={handleBulkDelete}
              onBulkDownload={handleBulkDownload}
              onClearSelection={() => setSelected(new Set())}
            />

            <UploadDropzone onDrop={handleUploadDrop} uploadProgress={uploadProgress} onRetry={handleRetryUpload}>
              {(currentFolderId ? isLoading : isRootLoading) ? (
                <div style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#94a3b8' }}>
                  Loading...
                </div>
              ) : (
                <FileList
                  folders={folders}
                  files={files}
                  viewMode={viewMode}
                  selected={selected}
                  onSelect={setSelected}
                  onFolderClick={handleFolderClick}
                  onFileClick={handleFileClick}
                  onToggleStar={handleToggleStar}
                  onContextMenu={handleContextMenu}
                  sortKey={sortKey}
                  onSortChange={setSortKey}
                />
              )}
            </UploadDropzone>
          </>
        )}
      </div>

      {previewFile && (
        <PreviewPane
          file={previewFile}
          onClose={() => setPreviewFile(null)}
        />
      )}

      {/* Hidden file input for upload button */}
      <input
        ref={uploadInputRef}
        type="file"
        multiple
        style={{ display: 'none' }}
        onChange={(event) => {
          const selectedFiles = takeInputFiles(event);
          if (selectedFiles.length) void handleUpload(selectedFiles);
        }}
      />

      <input
        ref={cameraInputRef}
        type="file"
        accept="image/*"
        capture="environment"
        style={{ display: 'none' }}
        onChange={(event) => {
          const selectedFiles = takeInputFiles(event);
          if (selectedFiles.length) void handleUpload(selectedFiles);
        }}
      />

      <input
        ref={folderUploadInputRef}
        type="file"
        multiple
        style={{ display: 'none' }}
        onChange={(event) => {
          const selectedFiles = takeInputFiles(event);
          if (selectedFiles.length) void handleFolderUpload(selectedFiles);
        }}
        {...({ webkitdirectory: '', directory: '' } as Record<string, string>)}
      />

      {/* New Folder Modal */}
      <NewFolderModal
        isOpen={showNewFolderModal}
        onClose={() => setShowNewFolderModal(false)}
        onCreate={handleCreateFolder}
      />

      <MoveDialog
        isOpen={!!moveTarget}
        target={moveTarget}
        workspaces={workspaces}
        onClose={() => setMoveTarget(null)}
        onMove={handleMove}
      />

      <ShareDialog
        isOpen={!!shareTarget}
        target={shareTarget}
        onClose={() => setShareTarget(null)}
      />

      <UploadRequestDialog
        isOpen={!!uploadRequestFolder}
        folder={uploadRequestFolder}
        onClose={() => setUploadRequestFolder(null)}
      />

      <MobileMetadataSheet
        open={!!pendingMetadataUpload}
        files={pendingMetadataUpload?.candidates.map((candidate) => candidate.file) || []}
        fields={pendingMetadataUpload?.fields || []}
        onClose={() => setPendingMetadataUpload(null)}
        onSubmit={(metadataValues) => {
          const pending = pendingMetadataUpload;
          setPendingMetadataUpload(null);
          if (pending) void uploadCandidates(pending.candidates, metadataValues);
        }}
      />

      {/* Rename Dialog */}
      {renamingItem && (
        <div style={{
          position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.4)', zIndex: 100,
          display: 'flex', alignItems: 'center', justifyContent: 'center',
        }} onClick={(e) => e.target === e.currentTarget && setRenamingItem(null)}>
          <div style={{ background: '#fff', borderRadius: 8, padding: 24, width: 360, boxShadow: '0 4px 24px rgba(0,0,0,0.15)' }}>
            <div style={{ fontSize: 16, fontWeight: 600, marginBottom: 16 }}>
              Rename {renamingItem.type}
            </div>
            <input
              autoFocus
              value={renameValue}
              onChange={(e) => setRenameValue(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && renameValue.trim()) {
                  if (renamingItem.type === 'folder') {
                    renameFolder.mutate({ id: renamingItem.id, name: renameValue.trim() });
                  } else {
                    renameFile.mutate({ id: renamingItem.id, name: renameValue.trim() });
                  }
                  setRenamingItem(null);
                }
                if (e.key === 'Escape') setRenamingItem(null);
              }}
              style={{ width: '100%', padding: '8px 12px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 14, boxSizing: 'border-box', marginBottom: 12 }}
            />
            <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
              <button onClick={() => setRenamingItem(null)} style={{ padding: '8px 16px', border: '1px solid #d1d5db', borderRadius: 6, background: 'none', cursor: 'pointer', fontSize: 13 }}>
                Cancel
              </button>
              <button
                onClick={() => {
                  if (!renameValue.trim()) return;
                  if (renamingItem.type === 'folder') {
                    renameFolder.mutate({ id: renamingItem.id, name: renameValue.trim() });
                  } else {
                    renameFile.mutate({ id: renamingItem.id, name: renameValue.trim() });
                  }
                  setRenamingItem(null);
                }}
                style={{ padding: '8px 16px', border: 'none', borderRadius: 6, background: '#2563eb', color: '#fff', cursor: 'pointer', fontSize: 13 }}
              >
                Rename
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Context Menu */}
      {contextMenu && contextMenu.items.length > 0 && (
        <ContextMenu
          x={contextMenu.x}
          y={contextMenu.y}
          items={contextMenu.items}
          onClose={() => setContextMenu(null)}
        />
      )}
    </div>
  );
}
