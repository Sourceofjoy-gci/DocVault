import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { syncApi } from '../api/client';
import type { SyncDevice, SyncEvent } from '../types';

export default function AdminDevices() {
  const [devices, setDevices] = useState<SyncDevice[]>([]);
  const [events, setEvents] = useState<SyncEvent[]>([]);
  const [name, setName] = useState('Desktop');
  const [platform, setPlatform] = useState('windows');
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [deviceResponse, changeResponse] = await Promise.all([
        syncApi.devices(),
        syncApi.changes(0),
      ]);
      setDevices(deviceResponse.data || []);
      setEvents(changeResponse.data.events || []);
    } catch {
      setDevices([]);
      setEvents([]);
      toast.error('Sync devices could not be loaded');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const register = async () => {
    try {
      await syncApi.registerDevice({
        name,
        platform,
        selective_sync: { workspace_ids: [] },
        bandwidth_preference: 'wifi_only',
        offline_enabled: true,
      });
      toast.success('Device registered');
      await load();
    } catch {
      toast.error('Device could not be registered');
    }
  };

  const toggleOffline = async (device: SyncDevice) => {
    try {
      await syncApi.updateDevice(device.id, { offline_enabled: !device.offline_enabled });
      await load();
    } catch {
      toast.error('Device could not be updated');
    }
  };

  const revoke = async (device: SyncDevice) => {
    if (!window.confirm(`Revoke ${device.name}?`)) return;
    try {
      await syncApi.revokeDevice(device.id);
      toast.success('Device revoked');
      await load();
    } catch {
      toast.error('Device could not be revoked');
    }
  };

  return (
    <div>
      <div style={{ marginBottom: 16 }}>
        <h1 style={{ margin: 0, fontSize: 24 }}>Sync Devices</h1>
        <p style={{ margin: '4px 0 0', color: '#64748b', fontSize: 13 }}>Registered desktop/mobile clients, offline preferences, and sync changes.</p>
      </div>

      <section style={{ border: '1px solid #e5e7eb', borderRadius: 8, background: '#fff', padding: 14, marginBottom: 16 }}>
        <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) 160px 110px', gap: 8 }}>
          <input value={name} onChange={(event) => setName(event.target.value)} style={{ padding: '8px 10px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 13 }} />
          <select value={platform} onChange={(event) => setPlatform(event.target.value)} style={{ padding: '8px 10px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 13 }}>
            <option value="windows">Windows</option>
            <option value="macos">macOS</option>
            <option value="ios">iOS</option>
            <option value="android">Android</option>
          </select>
          <button onClick={register} style={{ padding: '8px 12px', border: 'none', borderRadius: 6, background: '#2563eb', color: '#fff', cursor: 'pointer', fontSize: 13 }}>
            Register
          </button>
        </div>
      </section>

      <section style={{ border: '1px solid #e5e7eb', borderRadius: 8, background: '#fff', overflow: 'hidden', marginBottom: 16 }}>
        {loading ? (
          <p style={{ padding: 14, color: '#94a3b8' }}>Loading devices...</p>
        ) : devices.length === 0 ? (
          <p style={{ padding: 14, color: '#94a3b8' }}>No sync devices registered.</p>
        ) : (
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
            <thead>
              <tr style={{ textAlign: 'left', color: '#64748b', borderBottom: '1px solid #f1f5f9' }}>
                <th style={{ padding: 12 }}>Device</th>
                <th style={{ padding: 12 }}>Bandwidth</th>
                <th style={{ padding: 12 }}>Offline</th>
                <th style={{ padding: 12 }}>Status</th>
                <th style={{ padding: 12, width: 160 }}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {devices.map((device) => (
                <tr key={device.id} style={{ borderBottom: '1px solid #f8fafc' }}>
                  <td style={{ padding: 12 }}>
                    <div style={{ fontWeight: 600 }}>{device.name}</div>
                    <div style={{ color: '#94a3b8', fontSize: 11 }}>{device.platform}</div>
                  </td>
                  <td style={{ padding: 12 }}>{device.bandwidth_preference}</td>
                  <td style={{ padding: 12 }}>{device.offline_enabled ? 'enabled' : 'disabled'}</td>
                  <td style={{ padding: 12 }}>{device.is_revoked ? 'revoked' : 'active'}</td>
                  <td style={{ padding: 12 }}>
                    <div style={{ display: 'flex', gap: 6 }}>
                      <button onClick={() => toggleOffline(device)} disabled={device.is_revoked} style={{ padding: '5px 9px', border: '1px solid #d1d5db', borderRadius: 5, background: '#fff', cursor: 'pointer', fontSize: 12 }}>Offline</button>
                      <button onClick={() => revoke(device)} disabled={device.is_revoked} style={{ padding: '5px 9px', border: '1px solid #dc2626', borderRadius: 5, background: device.is_revoked ? '#f8fafc' : '#dc2626', color: device.is_revoked ? '#94a3b8' : '#fff', cursor: device.is_revoked ? 'default' : 'pointer', fontSize: 12 }}>Revoke</button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <section style={{ border: '1px solid #e5e7eb', borderRadius: 8, background: '#fff', padding: 14 }}>
        <h2 style={{ margin: '0 0 10px', fontSize: 16 }}>Recent Changes</h2>
        {events.length === 0 ? (
          <p style={{ color: '#94a3b8' }}>No sync changes recorded.</p>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            {events.map((event) => (
              <div key={event.id} style={{ borderTop: '1px solid #f1f5f9', paddingTop: 8 }}>
                <div style={{ fontWeight: 600 }}>{event.event_type} revision {event.revision}</div>
                <div style={{ color: '#64748b', fontSize: 12 }}>{event.resource_type} {event.resource_id}</div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
