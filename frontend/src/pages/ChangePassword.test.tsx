import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import ChangePassword from './ChangePassword';

const completePasswordChange = vi.fn();

vi.mock('../context/AuthContext', () => ({
  useAuth: () => ({ completePasswordChange }),
}));

describe('ChangePassword', () => {
  afterEach(cleanup);

  it('submits a valid password change and returns to the repository', async () => {
    completePasswordChange.mockResolvedValueOnce(undefined);
    render(<MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}><ChangePassword /></MemoryRouter>);

    fireEvent.change(screen.getByLabelText('Current password'), { target: { value: 'Temporary1!' } });
    fireEvent.change(screen.getByLabelText('New password'), { target: { value: 'Permanent123!' } });
    fireEvent.change(screen.getByLabelText('Confirm new password'), { target: { value: 'Permanent123!' } });
    fireEvent.click(screen.getByRole('button', { name: 'Change password' }));

    await waitFor(() => expect(completePasswordChange).toHaveBeenCalledWith('Temporary1!', 'Permanent123!'));
  });

  it('rejects a short or mismatched new password before calling the API', () => {
    completePasswordChange.mockClear();
    render(<MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}><ChangePassword /></MemoryRouter>);

    fireEvent.change(screen.getByLabelText('Current password'), { target: { value: 'Temporary1!' } });
    fireEvent.change(screen.getByLabelText('New password'), { target: { value: 'short' } });
    fireEvent.change(screen.getByLabelText('Confirm new password'), { target: { value: 'different' } });
    fireEvent.click(screen.getByRole('button', { name: 'Change password' }));

    expect(screen.getByRole('alert').textContent).toContain('at least 12 characters');
    expect(completePasswordChange).not.toHaveBeenCalled();
  });
});
