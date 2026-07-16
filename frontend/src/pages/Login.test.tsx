import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import Login from './Login';

const login = vi.fn();

vi.mock('../context/AuthContext', () => ({
  useAuth: () => ({ login }),
}));

describe('Login', () => {
  beforeEach(() => {
    login.mockReset();
  });

  it('shows friendly feedback for rejected credentials without reloading', async () => {
    login.mockRejectedValue({ response: { status: 401 } });
    const user = userEvent.setup();
    render(<Login />);

    await user.type(screen.getByPlaceholderText('Email'), 'wrong@example.com');
    await user.type(screen.getByPlaceholderText('Password'), 'wrong-password');
    await user.click(screen.getByRole('button', { name: 'Login' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Incorrect email or password');
    expect(screen.getByRole('button', { name: 'Login' })).toBeEnabled();
  });

  it('disables submission while authentication is pending', async () => {
    login.mockReturnValue(new Promise(() => undefined));
    const user = userEvent.setup();
    render(<Login />);

    await user.type(screen.getByPlaceholderText('Email'), 'admin@example.com');
    await user.type(screen.getByPlaceholderText('Password'), 'admin123');
    await user.click(screen.getByRole('button', { name: 'Login' }));

    expect(screen.getByRole('button', { name: 'Logging in...' })).toBeDisabled();
    expect(login).toHaveBeenCalledTimes(1);
  });
});
