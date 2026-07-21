import { FormEvent, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import JudiciaryLogo from '../components/home/JudiciaryLogo';

function errorMessage(error: unknown) {
  const candidate = error as { response?: { data?: { detail?: string } }; message?: string };
  return candidate.response?.data?.detail || candidate.message || 'Password change failed. Please try again.';
}

export default function ChangePassword() {
  const navigate = useNavigate();
  const { completePasswordChange } = useAuth();
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmation, setConfirmation] = useState('');
  const [error, setError] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError('');
    if (newPassword.length < 12) {
      setError('The new password must be at least 12 characters.');
      return;
    }
    if (newPassword !== confirmation) {
      setError('The new passwords do not match.');
      return;
    }

    setIsSubmitting(true);
    try {
      await completePasswordChange(currentPassword, newPassword);
      navigate('/files', { replace: true });
    } catch (nextError) {
      setError(errorMessage(nextError));
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <main className="dv-password-change-page">
      <section className="dv-password-change-card" aria-labelledby="password-change-title">
        <JudiciaryLogo className="dv-login-logo" />
        <h1 id="password-change-title">Change your password</h1>
        <p>Your temporary password must be replaced before you can access DocuVault.</p>
        <form onSubmit={submit}>
          <label>
            <span>Current password</span>
            <input
              type="password"
              autoComplete="current-password"
              value={currentPassword}
              onChange={(event) => setCurrentPassword(event.target.value)}
              required
            />
          </label>
          <label>
            <span>New password</span>
            <input
              type="password"
              autoComplete="new-password"
              value={newPassword}
              onChange={(event) => setNewPassword(event.target.value)}
              minLength={12}
              required
            />
          </label>
          <label>
            <span>Confirm new password</span>
            <input
              type="password"
              autoComplete="new-password"
              value={confirmation}
              onChange={(event) => setConfirmation(event.target.value)}
              minLength={12}
              required
            />
          </label>
          {error && <div className="dv-auth-error" role="alert">{error}</div>}
          <button className="dv-login-submit" type="submit" disabled={isSubmitting}>
            {isSubmitting ? 'Changing password…' : 'Change password'}
          </button>
        </form>
      </section>
    </main>
  );
}
