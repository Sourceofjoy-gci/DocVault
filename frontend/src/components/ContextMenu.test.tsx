import { useState } from 'react';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import ContextMenu from './ContextMenu';

function MenuHarness({ action = vi.fn() }: { action?: () => void }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button onClick={() => setOpen(true)}>Open actions</button>
      {open && (
        <ContextMenu
          x={10}
          y={10}
          items={[
            { label: 'Open', onClick: action },
            { label: 'Unavailable', disabled: true, onClick: vi.fn() },
            { label: 'Delete', danger: true, onClick: vi.fn() },
          ]}
          onClose={() => setOpen(false)}
        />
      )}
    </>
  );
}

describe('ContextMenu', () => {
  it('uses menu semantics and moves focus with the keyboard', async () => {
    const user = userEvent.setup();
    render(<MenuHarness />);

    await user.click(screen.getByRole('button', { name: 'Open actions' }));

    expect(screen.getByRole('menu')).toBeInTheDocument();
    expect(screen.getByRole('menuitem', { name: 'Open' })).toHaveFocus();
    await user.keyboard('{ArrowDown}');
    expect(screen.getByRole('menuitem', { name: 'Delete' })).toHaveFocus();
    await user.keyboard('{Home}');
    expect(screen.getByRole('menuitem', { name: 'Open' })).toHaveFocus();
  });

  it('activates items and restores focus when dismissed', async () => {
    const user = userEvent.setup();
    const action = vi.fn();
    render(<MenuHarness action={action} />);

    const trigger = screen.getByRole('button', { name: 'Open actions' });
    await user.click(trigger);
    await user.keyboard('{Enter}');
    expect(action).toHaveBeenCalledOnce();

    await user.click(trigger);
    await user.keyboard('{Escape}');
    expect(screen.queryByRole('menu')).not.toBeInTheDocument();
    expect(trigger).toHaveFocus();
  });
});
