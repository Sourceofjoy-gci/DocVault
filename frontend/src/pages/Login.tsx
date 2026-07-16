import React, { useState } from 'react';
import { useAuth } from '../context/AuthContext';

export default function Login() {
  const { login } = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setIsSubmitting(true);
    try {
      await login(email, password);
      window.location.href = '/files';
    } catch (err: unknown) {
      const status = (err as { response?: { status?: number } })?.response?.status;
      setError(status === 401 ? 'Incorrect email or password' : 'Login failed. Please try again.');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div style={{ maxWidth: 400, margin: '80px auto', padding: 24, border: '1px solid #ddd', borderRadius: 8 }}>
      <h2>DocuVault Login</h2>
      <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
        <input type="email" placeholder="Email" value={email} onChange={(e) => setEmail(e.target.value)} required style={{ padding: 8 }} />
        <input type="password" placeholder="Password" value={password} onChange={(e) => setPassword(e.target.value)} required style={{ padding: 8 }} />
        {error && <p role="alert" style={{ color: 'red' }}>{error}</p>}
        <button
          type="submit"
          disabled={isSubmitting}
          style={{ padding: 8, background: '#2563eb', color: '#fff', border: 'none', borderRadius: 4 }}
        >
          {isSubmitting ? 'Logging in...' : 'Login'}
        </button>
      </form>
      <p style={{ marginTop: 12, textAlign: 'center' }}>
        No account? <a href="/register">Register</a>
      </p>
    </div>
  );
}
