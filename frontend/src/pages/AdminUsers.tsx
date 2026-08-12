import { useEffect, useMemo, useState } from 'react';
import toast from 'react-hot-toast';
import { rbacApi, usersApi } from '../api/client';
import { useAuth } from '../context/AuthContext';
import type { BusinessRole, Station, User } from '../types';

const DEFAULT_BUSINESS_ROLES: BusinessRole[] = [
  {
    id: 'master',
    slug: 'master',
    role_name: 'Master',
    description: 'Highest business oversight role.',
    role_level: 700,
    is_system_role: true,
    permissions: [],
  },
  {
    id: 'deputy_master',
    slug: 'deputy_master',
    role_name: 'Deputy Master',
    description: 'Operational supervision and assignment.',
    role_level: 600,
    is_system_role: true,
    permissions: [],
  },
  {
    id: 'assistant_master',
    slug: 'assistant_master',
    role_name: 'Assistant Master',
    description: 'Assigned estate-file review and verification.',
    role_level: 500,
    is_system_role: true,
    permissions: [],
  },
  {
    id: 'estate_examiner',
    slug: 'estate_examiner',
    role_name: 'Estate Examiner',
    description: 'Assigned content completeness examination.',
    role_level: 400,
    is_system_role: true,
    permissions: [],
  },
  {
    id: 'records_clerk',
    slug: 'records_clerk',
    role_name: 'Records Clerk',
    description: 'Registry metadata and physical file movement.',
    role_level: 300,
    is_system_role: true,
    permissions: [],
  },
  {
    id: 'data_capture_officer',
    slug: 'data_capture_officer',
    role_name: 'Data Capture Officer',
    description: 'Estate digitisation data capture.',
    role_level: 200,
    is_system_role: true,
    permissions: [],
  },
  {
    id: 'system_administrator',
    slug: 'system_administrator',
    role_name: 'System Administrator',
    description: 'Technical user, role, and system administration.',
    role_level: 900,
    is_system_role: true,
    permissions: [],
  },
];

const ensureRoles = (roles: BusinessRole[]) => (roles.length > 0 ? roles : DEFAULT_BUSINESS_ROLES);

export default function AdminUsers() {
  const { user: currentUser, hasPermission } = useAuth();
  const [users, setUsers] = useState<User[]>([]);
  const [roles, setRoles] = useState<BusinessRole[]>(DEFAULT_BUSINESS_ROLES);
  const [stations, setStations] = useState<Station[]>([]);
  const [selectedUserId, setSelectedUserId] = useState('');
  const [loading, setLoading] = useState(false);
  const [savingUser, setSavingUser] = useState(false);
  const [resettingPassword, setResettingPassword] = useState(false);
  const [loadNotice, setLoadNotice] = useState('');
  const [newEmail, setNewEmail] = useState('');
  const [newName, setNewName] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [newRoleSlug, setNewRoleSlug] = useState(DEFAULT_BUSINESS_ROLES[0].slug);
  const [editEmail, setEditEmail] = useState('');
  const [editName, setEditName] = useState('');
  const [resetPassword, setResetPassword] = useState('');
  const [confirmResetPassword, setConfirmResetPassword] = useState('');
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const [confirmingPermanentDelete, setConfirmingPermanentDelete] = useState(false);
  const [permanentlyDeleting, setPermanentlyDeleting] = useState(false);
  const [roleActionSlug, setRoleActionSlug] = useState('');
  const [selectedStationIds, setSelectedStationIds] = useState<string[]>([]);
  const [persistedStationIds, setPersistedStationIds] = useState<string[]>([]);
  const [savingStations, setSavingStations] = useState(false);
  const [stationSaveError, setStationSaveError] = useState('');

  const selectedUser = useMemo(
    () => users.find((item) => item.id === selectedUserId) || null,
    [selectedUserId, users],
  );

  const canViewUsers = hasPermission('users.view');
  const canCreateUsers = hasPermission('users.create');
  const canEditUsers = hasPermission('users.edit');
  const canDeactivateUsers = hasPermission('users.deactivate');
  const canDeleteUsers = hasPermission('users.delete');
  const canAssignRoles = hasPermission('roles.assign');
  const roleOptions = useMemo(() => ensureRoles(roles), [roles]);
  const isSelectedCurrentUser = Boolean(currentUser && selectedUser?.id === currentUser.id);
  const selectedUserStationKey = (selectedUser?.station_ids || []).join('\u0000');
  const stationEditorDisabled = isSelectedCurrentUser
    || savingStations
    || !selectedUser?.is_active
    || stations.length === 0;
  const selectedRoleSlugs = useMemo(() => new Set(selectedUser?.role_slugs || []), [selectedUser]);

  useEffect(() => {
    setEditEmail(selectedUser?.email || '');
    setEditName(selectedUser?.display_name || '');
    setResetPassword('');
    setConfirmResetPassword('');
    setConfirmingDelete(false);
    setConfirmingPermanentDelete(false);
    const stationIds = selectedUser?.station_ids || [];
    setSelectedStationIds(stationIds);
    setPersistedStationIds(stationIds);
    setStationSaveError('');
  }, [selectedUser?.id, selectedUser?.email, selectedUser?.display_name, selectedUserStationKey]);

  const load = async () => {
    if (!canViewUsers) return;
    setLoading(true);
    setLoadNotice('');

    const [usersResult, rolesResult, stationsResult] = await Promise.allSettled([
      usersApi.list(),
      rbacApi.roles(),
      rbacApi.stations(),
    ]);

    if (rolesResult.status === 'fulfilled') {
      const nextRoles = ensureRoles(rolesResult.value.data || []);
      setRoles(nextRoles);
      if (!newRoleSlug && nextRoles[0]) setNewRoleSlug(nextRoles[0].slug);
    } else {
      const nextRoles = DEFAULT_BUSINESS_ROLES;
      setRoles(nextRoles);
      if (!newRoleSlug && nextRoles[0]) setNewRoleSlug(nextRoles[0].slug);
      setLoadNotice('Live roles could not be loaded. Showing the default business role catalog.');
    }

    if (usersResult.status === 'fulfilled') {
      const nextUsers = usersResult.value.data.users || [];
      setUsers(nextUsers);
      setSelectedUserId((currentId) => {
        if (currentId && nextUsers.some((item: User) => item.id === currentId)) return currentId;
        return nextUsers[0]?.id || '';
      });
    } else {
      setLoadNotice((current) => current || 'Users could not be loaded.');
      toast.error('Users could not be loaded');
    }

    if (stationsResult.status === 'fulfilled') {
      setStations(stationsResult.value.data || []);
    } else {
      setStations([]);
      setLoadNotice((current) => current || 'Station catalog could not be loaded.');
    }

    setLoading(false);
  };

  useEffect(() => {
    void load();
  }, [canViewUsers]);

  const createUser = async () => {
    const roleSlug = newRoleSlug || roleOptions[0]?.slug || '';
    if (!newEmail.trim() || !newPassword || (canAssignRoles && !roleSlug)) return;
    try {
      await usersApi.create({
        email: newEmail.trim(),
        password: newPassword,
        display_name: newName.trim() || undefined,
        role_slugs: roleSlug ? [roleSlug] : [],
      });
      toast.success('User created');
      setNewEmail('');
      setNewName('');
      setNewPassword('');
      await load();
    } catch {
      toast.error('User could not be created');
    }
  };

  const assignRole = async (roleSlug: string) => {
    if (!selectedUser || !roleSlug || isSelectedCurrentUser) return;
    setRoleActionSlug(roleSlug);
    try {
      await rbacApi.assignRole(selectedUser.id, roleSlug);
      toast.success('Role assigned');
      await load();
    } catch {
      toast.error('Role could not be assigned');
    } finally {
      setRoleActionSlug('');
    }
  };

  const removeRole = async (roleSlug: string) => {
    if (!selectedUser || isSelectedCurrentUser) return;
    setRoleActionSlug(roleSlug);
    try {
      await rbacApi.removeRole(selectedUser.id, roleSlug);
      toast.success('Role removed');
      await load();
    } catch {
      toast.error('Role could not be removed');
    } finally {
      setRoleActionSlug('');
    }
  };

  const toggleStation = (stationId: string) => {
    setSelectedStationIds((current) =>
      current.includes(stationId)
        ? current.filter((id) => id !== stationId)
        : [...current, stationId],
    );
    setStationSaveError('');
  };

  const saveStationAssignments = async () => {
    if (!selectedUser || isSelectedCurrentUser) return;
    setSavingStations(true);
    setStationSaveError('');
    try {
      const catalogOrder = new Map(stations.map((station, index) => [station.id, index]));
      const stationIds = [...selectedStationIds].sort(
        (left, right) => (catalogOrder.get(left) ?? 0) - (catalogOrder.get(right) ?? 0),
      );
      const response = await rbacApi.replaceUserStations(selectedUser.id, stationIds);
      const savedStationIds = response.data?.station_ids || stationIds;
      setSelectedStationIds(savedStationIds);
      setPersistedStationIds(savedStationIds);
      toast.success('Station assignments saved');
      await load();
    } catch {
      setStationSaveError('Station assignments could not be saved');
      setSelectedStationIds(persistedStationIds);
    } finally {
      setSavingStations(false);
    }
  };

  const saveUser = async () => {
    const nextEmail = editEmail.trim();
    const nextName = editName.trim();
    if (!selectedUser || !nextEmail || !nextName) return;
    setSavingUser(true);
    try {
      await usersApi.update(selectedUser.id, { email: nextEmail, display_name: nextName });
      toast.success('User updated');
      await load();
    } catch (error) {
      const statusCode = (error as { response?: { status?: number } }).response?.status;
      toast.error(statusCode === 409 ? 'Email address is already registered' : 'User could not be updated');
    } finally {
      setSavingUser(false);
    }
  };

  const deleteUser = async () => {
    if (!selectedUser || isSelectedCurrentUser) return;
    try {
      await usersApi.deactivate(selectedUser.id);
      toast.success('User deactivated');
      setConfirmingDelete(false);
      await load();
    } catch {
      toast.error('User could not be deactivated');
    }
  };

  const permanentlyDeleteUser = async () => {
    if (!selectedUser || selectedUser.is_active || isSelectedCurrentUser) return;
    setPermanentlyDeleting(true);
    try {
      await usersApi.permanentDelete(selectedUser.id);
      toast.success('User permanently deleted');
      setConfirmingPermanentDelete(false);
      await load();
    } catch (error) {
      const response = (error as { response?: { status?: number; data?: { detail?: string } } }).response;
      toast.error(response?.status === 409 && response.data?.detail ? response.data.detail : 'User could not be permanently deleted');
    } finally {
      setPermanentlyDeleting(false);
    }
  };

  const resetSelectedUserPassword = async () => {
    if (!selectedUser || isSelectedCurrentUser) return;
    if (resetPassword.length < 8) {
      toast.error('Temporary password must be at least 8 characters');
      return;
    }
    if (resetPassword !== confirmResetPassword) {
      toast.error('Passwords do not match');
      return;
    }
    setResettingPassword(true);
    try {
      await usersApi.resetPassword(selectedUser.id, { new_password: resetPassword });
      toast.success('Password reset');
      setResetPassword('');
      setConfirmResetPassword('');
    } catch {
      toast.error('Password could not be reset');
    } finally {
      setResettingPassword(false);
    }
  };

  if (!canViewUsers) {
    return (
      <div>
        <h1 style={{ margin: '0 0 8px', fontSize: 24 }}>Users and Roles</h1>
        <p style={{ color: '#64748b' }}>You do not have permission to perform this action.</p>
      </div>
    );
  }

  return (
    <div style={{ display: 'grid', gridTemplateColumns: 'minmax(280px, 360px) minmax(0, 1fr)', gap: 20 }}>
      <section>
        <h1 style={{ margin: '0 0 8px', fontSize: 24 }}>Users and Roles</h1>
        <p style={{ margin: '0 0 16px', color: '#64748b', fontSize: 13 }}>Manage accounts and business RBAC assignments.</p>
        {loadNotice && (
          <p style={{ margin: '0 0 12px', color: '#92400e', background: '#fffbeb', border: '1px solid #fde68a', borderRadius: 6, padding: '8px 10px', fontSize: 12 }}>
            {loadNotice}
          </p>
        )}

        {canCreateUsers && (
          <div style={{ border: '1px solid #e5e7eb', borderRadius: 8, padding: 14, background: '#fff', marginBottom: 16 }}>
            <h2 style={{ margin: '0 0 12px', fontSize: 16 }}>Create User</h2>
            <div style={{ display: 'grid', gap: 8 }}>
              <input value={newEmail} onChange={(event) => setNewEmail(event.target.value)} placeholder="Email" style={{ padding: '9px 10px', border: '1px solid #d1d5db', borderRadius: 6 }} />
              <input value={newName} onChange={(event) => setNewName(event.target.value)} placeholder="Display name" style={{ padding: '9px 10px', border: '1px solid #d1d5db', borderRadius: 6 }} />
              <input value={newPassword} onChange={(event) => setNewPassword(event.target.value)} type="password" placeholder="Temporary password" style={{ padding: '9px 10px', border: '1px solid #d1d5db', borderRadius: 6 }} />
              <select value={newRoleSlug} onChange={(event) => setNewRoleSlug(event.target.value)} style={{ padding: '9px 10px', border: '1px solid #d1d5db', borderRadius: 6 }}>
                {roleOptions.map((role) => <option key={role.slug} value={role.slug}>{role.role_name}</option>)}
              </select>
              <button type="button" onClick={() => void createUser()} style={{ padding: '9px 12px', border: 'none', borderRadius: 6, background: '#2563eb', color: '#fff', cursor: 'pointer' }}>
                Create User
              </button>
            </div>
          </div>
        )}

        <div style={{ display: 'grid', gap: 6 }}>
          {loading ? <p style={{ color: '#64748b' }}>Loading...</p> : null}
          {users.map((item) => (
            <button
              key={item.id}
              type="button"
              data-testid={`user-row-${item.id}`}
              disabled={savingStations}
              onClick={() => setSelectedUserId(item.id)}
              style={{
                textAlign: 'left',
                padding: '10px 12px',
                border: '1px solid #e5e7eb',
                borderRadius: 6,
                background: selectedUserId === item.id ? '#eff6ff' : '#fff',
                cursor: savingStations ? 'not-allowed' : 'pointer',
                opacity: savingStations && selectedUserId !== item.id ? 0.65 : 1,
              }}
            >
              <strong style={{ display: 'block', fontSize: 13 }}>{item.display_name}</strong>
              <span style={{ color: '#64748b', fontSize: 12 }}>{item.email}</span>
            </button>
          ))}
        </div>
      </section>

      <section style={{ minWidth: 0 }}>
        {selectedUser ? (
          <div style={{ border: '1px solid #e5e7eb', borderRadius: 8, padding: 16, background: '#fff' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12, marginBottom: 16 }}>
              <div>
                <h2 style={{ margin: 0, fontSize: 18 }}>{selectedUser.display_name}</h2>
                <p style={{ margin: '4px 0 0', color: '#64748b', fontSize: 13 }}>{selectedUser.email}</p>
              </div>
              <span style={{ color: selectedUser.is_active ? '#166534' : '#991b1b', fontSize: 12 }}>
                {selectedUser.is_active ? 'Active' : 'Inactive'}
              </span>
            </div>

            {canEditUsers && (
              <div style={{ borderBottom: '1px solid #e5e7eb', paddingBottom: 16, marginBottom: 16 }}>
                <h3 style={{ margin: '0 0 10px', fontSize: 15 }}>Edit User</h3>
                <div style={{ display: 'grid', gap: 8 }}>
                  <input
                    aria-label="Edit email"
                    type="email"
                    value={editEmail}
                    onChange={(event) => setEditEmail(event.target.value)}
                    placeholder="Email"
                    style={{ padding: '9px 10px', border: '1px solid #d1d5db', borderRadius: 6 }}
                  />
                  <input
                    aria-label="Edit display name"
                    value={editName}
                    onChange={(event) => setEditName(event.target.value)}
                    placeholder="Display name"
                    style={{ padding: '9px 10px', border: '1px solid #d1d5db', borderRadius: 6 }}
                  />
                  <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                    <button
                      type="button"
                      onClick={() => void saveUser()}
                      disabled={savingUser || !editEmail.trim() || !editName.trim()}
                      style={{ padding: '9px 12px', border: 'none', borderRadius: 6, background: '#2563eb', color: '#fff', cursor: savingUser || !editEmail.trim() || !editName.trim() ? 'not-allowed' : 'pointer', opacity: savingUser || !editEmail.trim() || !editName.trim() ? 0.65 : 1 }}
                    >
                      Save Changes
                    </button>
                    {canDeactivateUsers && selectedUser.is_active && !isSelectedCurrentUser && !confirmingDelete && (
                      <button
                        type="button"
                        onClick={() => setConfirmingDelete(true)}
                        style={{ padding: '9px 12px', border: '1px solid #ef4444', borderRadius: 6, background: '#fff', color: '#dc2626', cursor: 'pointer' }}
                      >
                        Deactivate User
                      </button>
                    )}
                  </div>
                  {canDeactivateUsers && selectedUser.is_active && !isSelectedCurrentUser && confirmingDelete && (
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap', color: '#991b1b', fontSize: 13 }}>
                      <span>Deactivate this account?</span>
                      <button type="button" onClick={() => void deleteUser()} style={{ padding: '7px 10px', border: 'none', borderRadius: 6, background: '#dc2626', color: '#fff', cursor: 'pointer' }}>
                        Confirm Deactivate
                      </button>
                      <button type="button" onClick={() => setConfirmingDelete(false)} style={{ padding: '7px 10px', border: '1px solid #d1d5db', borderRadius: 6, background: '#fff', color: '#334155', cursor: 'pointer' }}>
                        Cancel
                      </button>
                    </div>
                  )}
                </div>
              </div>
            )}

            {canDeleteUsers && !selectedUser.is_active && !isSelectedCurrentUser && (
              <div style={{ borderBottom: '1px solid #e5e7eb', paddingBottom: 16, marginBottom: 16 }}>
                <h3 style={{ margin: '0 0 6px', fontSize: 15 }}>Permanent Deletion</h3>
                <p style={{ margin: '0 0 10px', color: '#64748b', fontSize: 12 }}>
                  Remove this inactive account and account records from the database.
                </p>
                {!confirmingPermanentDelete ? (
                  <button
                    type="button"
                    onClick={() => setConfirmingPermanentDelete(true)}
                    style={{ padding: '9px 12px', border: '1px solid #7f1d1d', borderRadius: 6, background: '#fff', color: '#991b1b', cursor: 'pointer' }}
                  >
                    Permanently Delete User
                  </button>
                ) : (
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap', color: '#991b1b', fontSize: 13 }}>
                    <span>Permanently delete this account?</span>
                    <button
                      type="button"
                      onClick={() => void permanentlyDeleteUser()}
                      disabled={permanentlyDeleting}
                      style={{ padding: '7px 10px', border: 'none', borderRadius: 6, background: '#7f1d1d', color: '#fff', cursor: permanentlyDeleting ? 'not-allowed' : 'pointer', opacity: permanentlyDeleting ? 0.65 : 1 }}
                    >
                      {permanentlyDeleting ? 'Deleting...' : 'Confirm Permanent Delete'}
                    </button>
                    <button type="button" onClick={() => setConfirmingPermanentDelete(false)} style={{ padding: '7px 10px', border: '1px solid #d1d5db', borderRadius: 6, background: '#fff', color: '#334155', cursor: 'pointer' }}>
                      Cancel
                    </button>
                  </div>
                )}
              </div>
            )}

            {canEditUsers && (
              <div style={{ borderBottom: '1px solid #e5e7eb', paddingBottom: 16, marginBottom: 16 }}>
                <h3 style={{ margin: '0 0 6px', fontSize: 15 }}>Reset Password</h3>
                <p style={{ margin: '0 0 10px', color: '#64748b', fontSize: 12 }}>
                  Set a temporary password for this user. Share it through an approved channel.
                </p>
                {isSelectedCurrentUser ? (
                  <p style={{ margin: 0, color: '#92400e', background: '#fffbeb', border: '1px solid #fde68a', borderRadius: 6, padding: '8px 10px', fontSize: 12 }}>
                    Password reset for your own account is disabled in this admin panel.
                  </p>
                ) : (
                  <div style={{ display: 'grid', gap: 8 }}>
                    <input
                      aria-label="New temporary password"
                      type="password"
                      value={resetPassword}
                      onChange={(event) => setResetPassword(event.target.value)}
                      placeholder="New temporary password"
                      style={{ padding: '9px 10px', border: '1px solid #d1d5db', borderRadius: 6 }}
                    />
                    <input
                      aria-label="Confirm temporary password"
                      type="password"
                      value={confirmResetPassword}
                      onChange={(event) => setConfirmResetPassword(event.target.value)}
                      placeholder="Confirm temporary password"
                      style={{ padding: '9px 10px', border: '1px solid #d1d5db', borderRadius: 6 }}
                    />
                    <div>
                      <button
                        type="button"
                        onClick={() => void resetSelectedUserPassword()}
                        disabled={resettingPassword || resetPassword.length < 8 || resetPassword !== confirmResetPassword}
                        style={{
                          padding: '9px 12px',
                          border: '1px solid #d97706',
                          borderRadius: 6,
                          background: '#fff7ed',
                          color: '#9a3412',
                          cursor: resettingPassword || resetPassword.length < 8 || resetPassword !== confirmResetPassword ? 'not-allowed' : 'pointer',
                          opacity: resettingPassword || resetPassword.length < 8 || resetPassword !== confirmResetPassword ? 0.65 : 1,
                        }}
                      >
                        {resettingPassword ? 'Resetting...' : 'Reset Password'}
                      </button>
                    </div>
                  </div>
                )}
              </div>
            )}

            <h3 style={{ margin: '0 0 6px', fontSize: 15 }}>Role Management</h3>
            <p style={{ margin: '0 0 10px', color: '#64748b', fontSize: 12 }}>
              Add or remove business roles for this user.
            </p>
            {isSelectedCurrentUser && (
              <p style={{ margin: '0 0 10px', color: '#92400e', background: '#fffbeb', border: '1px solid #fde68a', borderRadius: 6, padding: '8px 10px', fontSize: 12 }}>
                Role changes for your own account are disabled.
              </p>
            )}
            <div style={{ display: 'grid', gap: 8, marginBottom: 16 }}>
              {roleOptions.map((role) => {
                const assigned = selectedRoleSlugs.has(role.slug);
                const busy = roleActionSlug === role.slug;
                return (
                  <div key={role.slug} data-testid={`role-row-${role.slug}`} style={{ display: 'flex', justifyContent: 'space-between', gap: 12, alignItems: 'center', border: '1px solid #e5e7eb', borderRadius: 6, padding: '9px 10px' }}>
                    <div style={{ minWidth: 0 }}>
                      <strong style={{ display: 'block', fontSize: 13 }}>{role.role_name}</strong>
                      <span style={{ display: 'block', color: '#64748b', fontSize: 12 }}>{role.description}</span>
                    </div>
                    <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexShrink: 0 }}>
                      <span style={{ color: assigned ? '#166534' : '#64748b', fontSize: 12 }}>
                        {assigned ? 'Assigned' : 'Not assigned'}
                      </span>
                      {canAssignRoles && !isSelectedCurrentUser && (
                        <button
                          type="button"
                          data-testid={`role-action-${role.slug}`}
                          onClick={() => assigned ? void removeRole(role.slug) : void assignRole(role.slug)}
                          disabled={Boolean(roleActionSlug)}
                          style={{
                            padding: '7px 10px',
                            border: assigned ? '1px solid #ef4444' : 'none',
                            borderRadius: 6,
                            background: assigned ? '#fff' : '#2563eb',
                            color: assigned ? '#dc2626' : '#fff',
                            cursor: roleActionSlug ? 'not-allowed' : 'pointer',
                            opacity: roleActionSlug && !busy ? 0.55 : 1,
                          }}
                        >
                          {busy ? 'Saving...' : assigned ? 'Remove' : 'Add'}
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>

            {canAssignRoles && (
              <div style={{ borderTop: '1px solid #e5e7eb', paddingTop: 16, marginTop: 16 }}>
                <fieldset
                  disabled={stationEditorDisabled}
                  style={{ margin: 0, padding: 0, border: 0 }}
                >
                  <legend style={{ margin: '0 0 6px', padding: 0, fontSize: 15, fontWeight: 600 }}>
                    Station Assignments
                  </legend>
                  <p style={{ margin: '0 0 10px', color: '#64748b', fontSize: 12 }}>
                    Assign one or more Region / Office stations. These assignments become effective when the user has the Assistant Master role.
                  </p>
                  {isSelectedCurrentUser && (
                    <p style={{ margin: '0 0 10px', color: '#92400e', background: '#fffbeb', border: '1px solid #fde68a', borderRadius: 6, padding: '8px 10px', fontSize: 12 }}>
                      Station changes for your own account are disabled.
                    </p>
                  )}
                  {!selectedUser.is_active && (
                    <p style={{ margin: '0 0 10px', color: '#92400e', background: '#fffbeb', border: '1px solid #fde68a', borderRadius: 6, padding: '8px 10px', fontSize: 12 }}>
                      Station assignments can be changed only for active users.
                    </p>
                  )}
                  {stations.length === 0 && (
                    <p style={{ margin: '0 0 10px', color: '#92400e', background: '#fffbeb', border: '1px solid #fde68a', borderRadius: 6, padding: '8px 10px', fontSize: 12 }}>
                      Station assignments are unavailable until the station catalog loads.
                    </p>
                  )}
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))', gap: 8 }}>
                    {stations.map((station) => (
                      <label key={station.id} style={{ display: 'flex', alignItems: 'center', gap: 8, border: '1px solid #e5e7eb', borderRadius: 6, padding: '8px 10px', fontSize: 13 }}>
                        <input
                          type="checkbox"
                          checked={selectedStationIds.includes(station.id)}
                          onChange={() => toggleStation(station.id)}
                        />
                        {station.label}
                      </label>
                    ))}
                  </div>
                  {stationSaveError && (
                    <p role="alert" style={{ margin: '10px 0 0', color: '#b91c1c', fontSize: 12 }}>
                      {stationSaveError}
                    </p>
                  )}
                  <button
                    type="button"
                    onClick={() => void saveStationAssignments()}
                    disabled={stationEditorDisabled}
                    style={{ marginTop: 12, padding: '9px 12px', border: 'none', borderRadius: 6, background: '#2563eb', color: '#fff', cursor: stationEditorDisabled ? 'not-allowed' : 'pointer', opacity: stationEditorDisabled ? 0.65 : 1 }}
                  >
                    {savingStations ? 'Saving...' : 'Save Station Assignments'}
                  </button>
                </fieldset>
              </div>
            )}

            <h3 style={{ margin: '16px 0 10px', fontSize: 15 }}>Effective Permissions</h3>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 6 }}>
              {(selectedUser.permissions || []).map((permission) => (
                <span key={permission} style={{ border: '1px solid #e5e7eb', borderRadius: 6, padding: '6px 8px', fontSize: 12, color: '#334155' }}>{permission}</span>
              ))}
            </div>
          </div>
        ) : (
          <div style={{ color: '#64748b' }}>Select a user.</div>
        )}
      </section>
    </div>
  );
}
