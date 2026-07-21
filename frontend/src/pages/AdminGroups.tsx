import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { permissionsApi, usersApi } from '../api/client';
import { useAuth } from '../context/AuthContext';
import type { Group, GroupMember, User } from '../types';

export default function AdminGroups() {
  const { hasPermission } = useAuth();
  const [groups, setGroups] = useState<Group[]>([]);
  const [selectedGroupId, setSelectedGroupId] = useState('');
  const [members, setMembers] = useState<GroupMember[]>([]);
  const [users, setUsers] = useState<User[]>([]);
  const [newGroupName, setNewGroupName] = useState('');
  const [userQuery, setUserQuery] = useState('');
  const [selectedUserId, setSelectedUserId] = useState('');
  const [loading, setLoading] = useState(false);

  const selectedGroup = groups.find((group) => group.id === selectedGroupId) || null;

  const loadGroups = useCallback(async () => {
    setLoading(true);
    try {
      const res = await permissionsApi.groups();
      const nextGroups = res.data || [];
      setGroups(nextGroups);
      if (!selectedGroupId && nextGroups.length > 0) {
        setSelectedGroupId(nextGroups[0].id);
      }
    } catch {
      toast.error('Groups could not be loaded');
      setGroups([]);
    } finally {
      setLoading(false);
    }
  }, [selectedGroupId]);

  const loadMembers = useCallback(async () => {
    if (!selectedGroupId) {
      setMembers([]);
      return;
    }
    try {
      const res = await permissionsApi.groupMembers(selectedGroupId);
      setMembers(res.data || []);
    } catch {
      toast.error('Group members could not be loaded');
      setMembers([]);
    }
  }, [selectedGroupId]);

  useEffect(() => {
    loadGroups();
  }, [loadGroups]);

  useEffect(() => {
    loadMembers();
  }, [loadMembers]);

  useEffect(() => {
    const handle = window.setTimeout(() => {
      usersApi.search(userQuery, 25)
        .then((res) => setUsers(res.data.users || []))
        .catch(() => setUsers([]));
    }, 250);
    return () => window.clearTimeout(handle);
  }, [userQuery]);

  if (!hasPermission('roles.assign')) {
    return (
      <div>
        <h2 style={{ marginBottom: 16 }}>Groups</h2>
        <p style={{ color: '#64748b' }}>You do not have permission to perform this action.</p>
      </div>
    );
  }

  const createGroup = async () => {
    const name = newGroupName.trim();
    if (!name) return;
    try {
      const res = await permissionsApi.createGroup(name);
      toast.success('Group created');
      setNewGroupName('');
      await loadGroups();
      setSelectedGroupId(res.data.id);
    } catch {
      toast.error('Could not create group');
    }
  };

  const addMember = async () => {
    if (!selectedGroupId || !selectedUserId) return;
    try {
      await permissionsApi.addGroupMember(selectedGroupId, selectedUserId);
      toast.success('Member added');
      setSelectedUserId('');
      await loadMembers();
    } catch {
      toast.error('Could not add member');
    }
  };

  const removeMember = async (member: GroupMember) => {
    try {
      await permissionsApi.removeGroupMember(member.group_id, member.user_id);
      toast.success('Member removed');
      await loadMembers();
    } catch {
      toast.error('Could not remove member');
    }
  };

  const deleteGroup = async (group: Group) => {
    if (!window.confirm(`Delete group "${group.name}"?`)) return;
    try {
      await permissionsApi.deleteGroup(group.id);
      toast.success('Group deleted');
      setSelectedGroupId('');
      await loadGroups();
    } catch {
      toast.error('Could not delete group');
    }
  };

  return (
    <div style={{ display: 'grid', gridTemplateColumns: '280px minmax(0, 1fr)', gap: 20, height: '100%' }}>
      <section style={{ minWidth: 0 }}>
        <h2 style={{ margin: '0 0 16px' }}>Groups</h2>
        <div style={{ display: 'flex', gap: 8, marginBottom: 12 }}>
          <input
            value={newGroupName}
            onChange={(event) => setNewGroupName(event.target.value)}
            onKeyDown={(event) => { if (event.key === 'Enter') createGroup(); }}
            placeholder="New group name"
            style={{ flex: 1, minWidth: 0, padding: '8px 10px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 13 }}
          />
          <button onClick={createGroup} style={{ padding: '8px 12px', border: 'none', borderRadius: 6, background: '#2563eb', color: '#fff', cursor: 'pointer', fontSize: 13 }}>
            Add
          </button>
        </div>
        {loading ? (
          <p style={{ color: '#94a3b8' }}>Loading...</p>
        ) : groups.length === 0 ? (
          <p style={{ color: '#94a3b8' }}>No groups.</p>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
            {groups.map((group) => (
              <button
                key={group.id}
                onClick={() => setSelectedGroupId(group.id)}
                style={{
                  textAlign: 'left',
                  padding: '10px 12px',
                  border: '1px solid #e5e7eb',
                  borderRadius: 6,
                  background: selectedGroupId === group.id ? '#eff6ff' : '#fff',
                  color: '#0f172a',
                  cursor: 'pointer',
                  fontSize: 13,
                }}
              >
                {group.name}
              </button>
            ))}
          </div>
        )}
      </section>

      <section style={{ minWidth: 0 }}>
        {selectedGroup ? (
          <>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, marginBottom: 16 }}>
              <div>
                <h3 style={{ margin: 0, fontSize: 18 }}>{selectedGroup.name}</h3>
                <div style={{ color: '#64748b', fontSize: 12 }}>{members.length} member{members.length === 1 ? '' : 's'}</div>
              </div>
              <button onClick={() => deleteGroup(selectedGroup)} style={{ padding: '7px 12px', border: '1px solid #ef4444', borderRadius: 6, background: 'none', color: '#ef4444', cursor: 'pointer', fontSize: 13 }}>
                Delete Group
              </button>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) minmax(0, 1fr) 96px', gap: 8, marginBottom: 16 }}>
              <input
                value={userQuery}
                onChange={(event) => setUserQuery(event.target.value)}
                placeholder="Search users"
                style={{ padding: '8px 10px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 13 }}
              />
              <select
                value={selectedUserId}
                onChange={(event) => setSelectedUserId(event.target.value)}
                style={{ minWidth: 0, padding: '8px 10px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 13 }}
              >
                <option value="">Choose user</option>
                {users.map((candidate) => (
                  <option key={candidate.id} value={candidate.id}>{candidate.display_name} ({candidate.email})</option>
                ))}
              </select>
              <button onClick={addMember} style={{ padding: '8px 12px', border: 'none', borderRadius: 6, background: '#2563eb', color: '#fff', cursor: 'pointer', fontSize: 13 }}>
                Add
              </button>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
              {members.map((member) => (
                <div key={member.id} style={{ display: 'flex', alignItems: 'center', gap: 12, padding: '10px 12px', border: '1px solid #e5e7eb', borderRadius: 6 }}>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ fontSize: 13, fontWeight: 600 }}>{member.display_name || member.user_id}</div>
                    <div style={{ fontSize: 11, color: '#64748b', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{member.email || member.user_id}</div>
                  </div>
                  <button onClick={() => removeMember(member)} style={{ padding: '6px 10px', border: '1px solid #d1d5db', borderRadius: 6, background: 'none', cursor: 'pointer', fontSize: 12 }}>
                    Remove
                  </button>
                </div>
              ))}
              {members.length === 0 && <p style={{ color: '#94a3b8' }}>No members in this group.</p>}
            </div>
          </>
        ) : (
          <p style={{ color: '#94a3b8' }}>Select a group to manage members.</p>
        )}
      </section>
    </div>
  );
}
