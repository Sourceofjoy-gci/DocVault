import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import NewFolderModal from './NewFolderModal';

describe('NewFolderModal', () => {
  it('exposes dialog semantics and closes with Escape from any control', async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    render(<NewFolderModal isOpen onClose={onClose} onCreate={vi.fn()} />);

    expect(screen.getByRole('dialog', { name: 'New Folder' })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Cancel' }));
    await user.keyboard('{Escape}');
    expect(onClose).toHaveBeenCalledTimes(2);
  });
});
