import { cleanup, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import Trash from './Trash';

const apiMocks = vi.hoisted(() => ({
  fileTrash: vi.fn(),
  folderTrash: vi.fn(),
  fileRestore: vi.fn(),
  folderRestore: vi.fn(),
  filePermanentDelete: vi.fn(),
  folderPermanentDelete: vi.fn(),
}));
const auth = vi.hoisted(() => ({
  user: {
    id: 'master-id',
    email: 'master@test.com',
    display_name: 'Master',
    role: 'viewer' as 'admin' | 'editor' | 'viewer',
    is_active: true,
    role_slugs: ['master'],
  },
}));

vi.mock('../api/client', () => ({
  filesApi: {
    trash: apiMocks.fileTrash,
    restore: apiMocks.fileRestore,
    permanentDelete: apiMocks.filePermanentDelete,
  },
  foldersApi: {
    trash: apiMocks.folderTrash,
    restore: apiMocks.folderRestore,
    permanentDelete: apiMocks.folderPermanentDelete,
  },
}));
vi.mock('../context/AuthContext', () => ({ useAuth: () => auth }));
vi.mock('react-hot-toast', () => ({
  default: { success: vi.fn(), error: vi.fn() },
}));

const trashedFile = {
  id: 'trashed-file-id',
  name: 'trashed.txt',
  size_bytes: 12,
  mime_type: 'text/plain',
  folder_id: 'folder-id',
  uploaded_by: 'owner-id',
  current_version_id: null,
  created_at: '2026-08-01T00:00:00Z',
  updated_at: '2026-08-01T00:00:00Z',
  is_deleted: true,
  deleted_at: '2026-08-11T00:00:00Z',
};

describe('Trash permanent-delete boundary', () => {
  beforeEach(() => {
    apiMocks.fileTrash.mockResolvedValue({ data: [trashedFile] });
    apiMocks.folderTrash.mockResolvedValue({ data: [] });
  });

  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
    auth.user.role = 'viewer';
    auth.user.role_slugs = ['master'];
  });

  it('hides Empty Trash from a Master', async () => {
    render(<Trash />);
    await screen.findByText('trashed.txt');

    expect(screen.queryByRole('button', { name: 'Empty Trash' })).toBeNull();
    expect(screen.getByRole('button', { name: 'Restore' })).toBeTruthy();
  });

  it('shows Empty Trash to a System Administrator', async () => {
    auth.user.role_slugs = ['system_administrator'];
    render(<Trash />);

    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Empty Trash' })).toBeTruthy();
    });
  });

  it('keeps legacy admin compatibility', async () => {
    auth.user.role = 'admin';
    auth.user.role_slugs = [];
    render(<Trash />);

    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Empty Trash' })).toBeTruthy();
    });
  });
});
