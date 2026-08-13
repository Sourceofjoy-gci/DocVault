import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import AdminUsers from './AdminUsers';

const apiMocks = vi.hoisted(() => ({
  list: vi.fn(),
  roles: vi.fn(),
  stations: vi.fn(),
  replaceUserStations: vi.fn(),
  assignRole: vi.fn(),
  removeRole: vi.fn(),
}));

vi.mock('../api/client', () => ({
  usersApi: {
    list: apiMocks.list,
    create: vi.fn(),
    update: vi.fn(),
    deactivate: vi.fn(),
    permanentDelete: vi.fn(),
    resetPassword: vi.fn(),
  },
  rbacApi: {
    roles: apiMocks.roles,
    stations: apiMocks.stations,
    replaceUserStations: apiMocks.replaceUserStations,
    assignRole: apiMocks.assignRole,
    removeRole: apiMocks.removeRole,
  },
}));

vi.mock('../context/AuthContext', () => ({
  useAuth: () => ({
    user: {
      id: 'admin-user-id',
      email: 'admin@test.com',
      display_name: 'Admin',
      role: 'admin',
      is_active: true,
    },
    hasPermission: (permission: string) =>
      ['users.view', 'roles.assign'].includes(permission),
  }),
}));

vi.mock('react-hot-toast', () => ({
  default: { success: vi.fn(), error: vi.fn() },
}));

const assistantUser = {
  id: 'assistant-user-id',
  email: 'assistant@test.com',
  display_name: 'Assistant Master',
  role: 'viewer' as const,
  is_active: true,
  role_slugs: ['assistant_master'],
  permissions: [],
  station_ids: ['mbabane', 'manzini'],
  stations: [
    { id: 'mbabane', label: 'Mbabane' },
    { id: 'manzini', label: 'Manzini' },
  ],
};

const stations = [
  { id: 'mbabane', label: 'Mbabane' },
  { id: 'manzini', label: 'Manzini' },
  { id: 'piggs_peak', label: "Pigg's Peak" },
];

describe('AdminUsers station assignments', () => {
  beforeEach(() => {
    apiMocks.list.mockResolvedValue({ data: { users: [assistantUser] } });
    apiMocks.roles.mockResolvedValue({ data: [] });
    apiMocks.stations.mockResolvedValue({ data: stations });
    apiMocks.replaceUserStations.mockResolvedValue({ data: undefined });
  });

  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it('edits and saves multiple stations from the backend catalog', async () => {
    render(<AdminUsers />);

    expect(await screen.findByRole('group', { name: 'Station Assignments' })).toBeTruthy();
    expect(screen.getByLabelText("Pigg's Peak")).toBeTruthy();
    await waitFor(() => {
      expect((screen.getByLabelText('Mbabane') as HTMLInputElement).checked).toBe(true);
      expect((screen.getByLabelText('Manzini') as HTMLInputElement).checked).toBe(true);
    });

    fireEvent.click(screen.getByLabelText('Manzini'));
    fireEvent.click(screen.getByLabelText("Pigg's Peak"));
    fireEvent.click(screen.getByRole('button', { name: 'Save Station Assignments' }));

    await waitFor(() => {
      expect(apiMocks.replaceUserStations).toHaveBeenCalledWith(
        'assistant-user-id',
        ['mbabane', 'piggs_peak'],
      );
    });
  });

  it('keeps the selected stations visible when saving fails', async () => {
    apiMocks.replaceUserStations.mockRejectedValueOnce(new Error('failed'));
    render(<AdminUsers />);
    await screen.findByRole('group', { name: 'Station Assignments' });

    fireEvent.click(screen.getByLabelText("Pigg's Peak"));
    fireEvent.click(screen.getByRole('button', { name: 'Save Station Assignments' }));

    expect(await screen.findByText('Station assignments could not be saved')).toBeTruthy();
    expect((screen.getByLabelText('Mbabane') as HTMLInputElement).checked).toBe(true);
    expect((screen.getByLabelText('Manzini') as HTMLInputElement).checked).toBe(true);
  });

  it('rolls back to the last successful server response when reloading users fails', async () => {
    apiMocks.list
      .mockResolvedValueOnce({ data: { users: [assistantUser] } })
      .mockRejectedValueOnce(new Error('reload failed'));
    apiMocks.replaceUserStations
      .mockResolvedValueOnce({ data: { station_ids: ['mbabane', 'piggs_peak'] } })
      .mockRejectedValueOnce(new Error('second save failed'));
    render(<AdminUsers />);
    await screen.findByRole('group', { name: 'Station Assignments' });

    fireEvent.click(screen.getByLabelText('Manzini'));
    fireEvent.click(screen.getByLabelText("Pigg's Peak"));
    fireEvent.click(screen.getByRole('button', { name: 'Save Station Assignments' }));
    await waitFor(() => expect(apiMocks.list).toHaveBeenCalledTimes(2));

    fireEvent.click(screen.getByLabelText('Mbabane'));
    fireEvent.click(screen.getByRole('button', { name: 'Save Station Assignments' }));
    expect(await screen.findByText('Station assignments could not be saved')).toBeTruthy();

    expect((screen.getByLabelText('Mbabane') as HTMLInputElement).checked).toBe(true);
    expect((screen.getByLabelText('Manzini') as HTMLInputElement).checked).toBe(false);
    expect((screen.getByLabelText("Pigg's Peak") as HTMLInputElement).checked).toBe(true);
  });

  it('prevents switching users while a station save is pending', async () => {
    let finishSave: ((value: { data: { station_ids: string[] } }) => void) | undefined;
    apiMocks.replaceUserStations.mockImplementationOnce(
      () => new Promise((resolve) => { finishSave = resolve; }),
    );
    apiMocks.list.mockResolvedValue({
      data: {
        users: [
          assistantUser,
          { ...assistantUser, id: 'second-user-id', email: 'second@test.com', display_name: 'Second User' },
        ],
      },
    });
    render(<AdminUsers />);
    await screen.findByRole('group', { name: 'Station Assignments' });

    fireEvent.click(screen.getByRole('button', { name: 'Save Station Assignments' }));
    await waitFor(() => {
      expect(screen.getByTestId('user-row-second-user-id')).toBeDisabled();
    });
    finishSave?.({ data: { station_ids: ['mbabane', 'manzini'] } });
    await waitFor(() => {
      expect(screen.getByTestId('user-row-second-user-id')).not.toBeDisabled();
    });
  });
});
