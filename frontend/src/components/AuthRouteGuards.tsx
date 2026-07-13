import { ReactNode } from 'react';
import { Navigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import ChangePassword from '../pages/ChangePassword';
import Layout from './Layout';

export function ProtectedRoute({ children }: { children: ReactNode }) {
  const { isAuthenticated, isLoading, passwordChangeRequired } = useAuth();
  if (isLoading) return <div>Loading...</div>;
  if (passwordChangeRequired) return <Navigate to="/change-password" replace />;
  return isAuthenticated ? <Layout>{children}</Layout> : <Navigate to="/login" replace />;
}

export function PasswordChangeRoute() {
  const { isAuthenticated, isLoading, passwordChangeRequired } = useAuth();
  if (isLoading) return <div>Loading...</div>;
  if (passwordChangeRequired) return <ChangePassword />;
  return <Navigate to={isAuthenticated ? '/files' : '/login'} replace />;
}
