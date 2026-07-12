import React from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { Toaster } from 'react-hot-toast';
import { AuthProvider, useAuth } from './context/AuthContext';
import { TooltipProvider } from './components/ui/tooltip';
import Layout from './components/Layout';
import HomePage from './pages/HomePage';
import Files from './pages/Files';
import Search from './pages/Search';
import Trash from './pages/Trash';
import SharedWithMe from './pages/SharedWithMe';
import Starred from './pages/Starred';
import EstateCapture from './pages/EstateCapture';
import EstateReports from './pages/EstateReports';
import AdminDashboard from './pages/AdminDashboard';
import AdminUsers from './pages/AdminUsers';
import AdminGroups from './pages/AdminGroups';
import AdminMetadata from './pages/AdminMetadata';
import AdminGovernance from './pages/AdminGovernance';
import AdminIndexing from './pages/AdminIndexing';
import AdminSecurity from './pages/AdminSecurity';
import AdminAudit from './pages/AdminAudit';
import AdminDataProtection from './pages/AdminDataProtection';
import AdminDisposition from './pages/AdminDisposition';
import AdminStorage from './pages/AdminStorage';
import AdminReports from './pages/AdminReports';
import AdminSystemHealth from './pages/AdminSystemHealth';
import AdminBackups from './pages/AdminBackups';
import DeveloperSettings from './pages/DeveloperSettings';
import WebhookSettings from './pages/WebhookSettings';
import AdminImportExport from './pages/AdminImportExport';
import AdminDevices from './pages/AdminDevices';
import UploadRequest from './pages/UploadRequest';

const queryClient = new QueryClient();

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { isAuthenticated, isLoading } = useAuth();
  if (isLoading) return <div>Loading...</div>;
  return isAuthenticated ? <Layout>{children}</Layout> : <Navigate to="/login" />;
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <TooltipProvider>
          <BrowserRouter>
            <Routes>
              <Route path="/login" element={<HomePage />} />
              <Route path="/register" element={<Navigate to="/login" replace />} />
              <Route path="/upload-request/:token" element={<UploadRequest />} />
              <Route path="/files" element={<ProtectedRoute><Files /></ProtectedRoute>} />
              <Route path="/files/:folderId" element={<ProtectedRoute><Files /></ProtectedRoute>} />
              <Route path="/search" element={<ProtectedRoute><Search /></ProtectedRoute>} />
              <Route path="/shared" element={<ProtectedRoute><SharedWithMe /></ProtectedRoute>} />
              <Route path="/starred" element={<ProtectedRoute><Starred /></ProtectedRoute>} />
              <Route path="/estate-capture" element={<ProtectedRoute><EstateCapture /></ProtectedRoute>} />
              <Route path="/estate-capture/:estateFileId" element={<ProtectedRoute><EstateCapture /></ProtectedRoute>} />
              <Route path="/estate-reports" element={<ProtectedRoute><EstateReports /></ProtectedRoute>} />
              <Route path="/trash" element={<ProtectedRoute><Trash /></ProtectedRoute>} />
              <Route path="/developer" element={<ProtectedRoute><DeveloperSettings /></ProtectedRoute>} />
              <Route path="/webhooks" element={<ProtectedRoute><WebhookSettings /></ProtectedRoute>} />
              <Route path="/admin" element={<ProtectedRoute><AdminDashboard /></ProtectedRoute>} />
              <Route path="/admin/users" element={<ProtectedRoute><AdminUsers /></ProtectedRoute>} />
              <Route path="/admin/groups" element={<ProtectedRoute><AdminGroups /></ProtectedRoute>} />
              <Route path="/admin/metadata" element={<ProtectedRoute><AdminMetadata /></ProtectedRoute>} />
              <Route path="/admin/governance" element={<ProtectedRoute><AdminGovernance /></ProtectedRoute>} />
              <Route path="/admin/indexing" element={<ProtectedRoute><AdminIndexing /></ProtectedRoute>} />
              <Route path="/admin/security" element={<ProtectedRoute><AdminSecurity /></ProtectedRoute>} />
              <Route path="/admin/audit" element={<ProtectedRoute><AdminAudit /></ProtectedRoute>} />
              <Route path="/admin/data-protection" element={<ProtectedRoute><AdminDataProtection /></ProtectedRoute>} />
              <Route path="/admin/disposition" element={<ProtectedRoute><AdminDisposition /></ProtectedRoute>} />
              <Route path="/admin/storage" element={<ProtectedRoute><AdminStorage /></ProtectedRoute>} />
              <Route path="/admin/reports" element={<ProtectedRoute><AdminReports /></ProtectedRoute>} />
              <Route path="/admin/system" element={<ProtectedRoute><AdminSystemHealth /></ProtectedRoute>} />
              <Route path="/admin/backups" element={<ProtectedRoute><AdminBackups /></ProtectedRoute>} />
              <Route path="/admin/import-export" element={<ProtectedRoute><AdminImportExport /></ProtectedRoute>} />
              <Route path="/admin/devices" element={<ProtectedRoute><AdminDevices /></ProtectedRoute>} />
              <Route path="/" element={<HomePage />} />
              <Route path="*" element={<Navigate to="/files" />} />
            </Routes>
          </BrowserRouter>
          <Toaster position="top-right" />
        </TooltipProvider>
      </AuthProvider>
    </QueryClientProvider>
  );
}
