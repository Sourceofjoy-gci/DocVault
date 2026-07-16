import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import Layout from './Layout';

vi.mock('../context/AuthContext', () => ({
  useAuth: () => ({ user: { email: 'user@example.com', role: 'user' }, logout: vi.fn() }),
}));
vi.mock('./SearchBar', () => ({ default: () => <div>Search</div> }));
vi.mock('./NotificationsMenu', () => ({ default: () => <div>Notifications</div> }));

describe('Layout mobile navigation', () => {
  it('opens as a dismissible navigation drawer', async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={['/files']}>
        <Layout><div>Files content</div></Layout>
      </MemoryRouter>
    );

    const toggle = screen.getByRole('button', { name: 'Open navigation' });
    const nav = screen.getByRole('navigation', { name: 'Primary' });
    expect(toggle).toHaveAttribute('aria-expanded', 'false');
    expect(nav).not.toHaveClass('is-open');

    await user.click(toggle);
    expect(toggle).toHaveAttribute('aria-expanded', 'true');
    expect(nav).toHaveClass('is-open');
    expect(screen.getByRole('button', { name: 'Close navigation' })).toBeInTheDocument();

    await user.keyboard('{Escape}');
    expect(nav).not.toHaveClass('is-open');
  });
});
