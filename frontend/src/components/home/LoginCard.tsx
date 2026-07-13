import { FormEvent, Ref, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import JudiciaryLogo from './JudiciaryLogo';
import LandingIcon from './LandingIcon';

interface LoginCardProps {
  cardRef?: Ref<HTMLElement>;
}

interface LoginErrors {
  email?: string;
  password?: string;
}

const emailPattern = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function validateLogin(email: string, password: string) {
  const errors: LoginErrors = {};
  const trimmedEmail = email.trim();

  if (!trimmedEmail) {
    errors.email = 'Enter your issued email address.';
  } else if (!emailPattern.test(trimmedEmail)) {
    errors.email = 'Enter a valid email address.';
  }

  if (!password) {
    errors.password = 'Enter your password.';
  }

  return errors;
}

export default function LoginCard({ cardRef }: LoginCardProps) {
  const navigate = useNavigate();
  const { login, isAuthenticated, isLoading, user } = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [rememberMe, setRememberMe] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errors, setErrors] = useState<LoginErrors>({});
  const [authError, setAuthError] = useState('');

  const disabled = isSubmitting || isLoading;

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setAuthError('');

    const nextErrors = validateLogin(email, password);
    setErrors(nextErrors);
    if (Object.keys(nextErrors).length > 0) return;

    setIsSubmitting(true);
    try {
      const result = await login(email.trim(), password, rememberMe);
      navigate(result.passwordChangeRequired ? '/change-password' : '/files', { replace: true });
    } catch {
      setAuthError('Invalid email or password. Please check your credentials and try again.');
    } finally {
      setIsSubmitting(false);
    }
  };

  if (isAuthenticated && user) {
    return (
      <aside className="dv-login-card dv-session-card" ref={cardRef}>
        <JudiciaryLogo className="dv-login-logo" />
        <span className="dv-card-lock">
          <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <path d="M5 11h14v8H5z" />
            <path d="M8 11V8a4 4 0 0 1 8 0v3" />
            <path d="m9 15 2 2 4-4" />
          </svg>
        </span>
        <h2>Archive Session Active</h2>
        <p>Signed in as {user.display_name || user.email}. Continue to the secure DocuVault repository.</p>
        <button className="dv-login-submit" type="button" onClick={() => navigate('/files')}>
          Open Repository
        </button>
      </aside>
    );
  }

  return (
    <aside className="dv-login-card" ref={cardRef}>
      <div className="dv-login-card-header">
        <JudiciaryLogo className="dv-login-logo" />
        <span className="dv-card-lock">
          <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <rect x="5" y="10" width="14" height="10" rx="2" />
            <path d="M8 10V7a4 4 0 0 1 8 0v3" />
            <path d="M12 14.5v2" />
          </svg>
        </span>
        <div>
          <h2>Sign In</h2>
        </div>
      </div>

      <form className="dv-login-form" onSubmit={handleSubmit} noValidate>
        <label className="dv-login-field">
          <span className="dv-field-label">Email address</span>
          <span className="dv-input-shell">
            <LandingIcon name="mail" size={19} />
            <input
              name="email"
              type="email"
              autoComplete="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              aria-invalid={Boolean(errors.email)}
              aria-describedby={errors.email ? 'email-error' : undefined}
              disabled={disabled}
              placeholder="Email address"
            />
          </span>
          {errors.email && <small id="email-error">{errors.email}</small>}
        </label>

        <label className="dv-login-field">
          <span className="dv-field-label">Password</span>
          <span className="dv-input-shell dv-password-shell">
            <LandingIcon name="lock" size={19} />
            <input
              name="password"
              type={showPassword ? 'text' : 'password'}
              autoComplete="current-password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              aria-invalid={Boolean(errors.password)}
              aria-describedby={errors.password ? 'password-error' : undefined}
              disabled={disabled}
              placeholder="Password"
            />
            <button
              type="button"
              onClick={() => setShowPassword((value) => !value)}
              aria-label={showPassword ? 'Hide password' : 'Show password'}
              disabled={disabled}
            >
              {showPassword ? (
                <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                  <path d="M3 3l18 18" />
                  <path d="M10.6 10.6A2 2 0 0 0 13.4 13.4" />
                  <path d="M9.5 5.4A9.8 9.8 0 0 1 12 5c5 0 8 4.5 8 7a6.4 6.4 0 0 1-1.5 3.3" />
                  <path d="M6.5 6.9C4.9 8.2 4 10 4 12c0 2.5 3 7 8 7 1.1 0 2.1-.2 3-.6" />
                </svg>
              ) : (
                <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                  <path d="M4 12c0-2.5 3-7 8-7s8 4.5 8 7-3 7-8 7-8-4.5-8-7Z" />
                  <circle cx="12" cy="12" r="2.5" />
                </svg>
              )}
            </button>
          </span>
          {errors.password && <small id="password-error">{errors.password}</small>}
        </label>

        <div className="dv-login-options">
          <label className="dv-check-row">
            <input
              type="checkbox"
              checked={rememberMe}
              onChange={(event) => setRememberMe(event.target.checked)}
              disabled={disabled}
            />
            <span>Remember me</span>
          </label>
          <a className="dv-forgot-link" href="mailto:support@docuvault.gov?subject=DocuVault password reset">
            Forgot password?
          </a>
        </div>

        <div className="dv-auth-error" aria-live="polite">
          {authError}
        </div>

        <button className="dv-login-submit" type="submit" disabled={disabled}>
          {isSubmitting ? (
            <>
              <span className="dv-spinner" aria-hidden="true" />
              Signing in
            </>
          ) : (
            <>
              <LandingIcon name="lock" size={17} />
              Sign In
            </>
          )}
        </button>
      </form>

      <p className="dv-restricted-notice">
        <LandingIcon name="shield" size={21} />
        <span>Authorized access only</span>
      </p>
    </aside>
  );
}
