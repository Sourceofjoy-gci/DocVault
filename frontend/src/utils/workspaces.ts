import type { Workspace } from '../types';

export type WorkspaceCategory = 'official' | 'operational' | 'personal' | 'dormant' | 'system';

const systemNamePattern = /\b(smoke|test|fixture|sample|demo|docker|chunk upload|load test)\b/i;
const officialNamePattern = /\b(estate|trust|insolvency|guardian|records?|archive|master)\b/i;
const operationalNamePattern = /\b(scan|scanning|qa|quality|verification|registry|intake|upload|review)\b/i;

export function workspaceFolderCount(workspace: Workspace) {
  return workspace.folder_count ?? 0;
}

export function workspaceFileCount(workspace: Workspace) {
  return workspace.file_count ?? 0;
}

export function isWorkspaceEmpty(workspace: Workspace) {
  const hasCountData = typeof workspace.folder_count === 'number' || typeof workspace.file_count === 'number';
  return hasCountData && workspaceFolderCount(workspace) === 0 && workspaceFileCount(workspace) === 0;
}

export function isSystemWorkspace(workspace: Workspace) {
  return systemNamePattern.test(workspace.name);
}

export function workspaceCategory(workspace: Workspace): WorkspaceCategory {
  if (isSystemWorkspace(workspace)) return 'system';
  if (workspace.type === 'records' || officialNamePattern.test(workspace.name)) return 'official';
  if (workspace.type === 'archived' || isWorkspaceEmpty(workspace)) return 'dormant';
  if (workspace.type === 'personal' || /^my workspace\b/i.test(workspace.name)) return 'personal';
  if (operationalNamePattern.test(workspace.name) || workspace.type === 'team' || workspace.type === 'department') {
    return 'operational';
  }
  return 'operational';
}

export function isHiddenWorkspace(workspace: Workspace) {
  return isSystemWorkspace(workspace) || isWorkspaceEmpty(workspace);
}

export function workspaceCategoryLabel(category: WorkspaceCategory) {
  switch (category) {
    case 'official':
      return 'Official records';
    case 'operational':
      return 'Operational';
    case 'personal':
      return 'User workspaces';
    case 'dormant':
      return 'Dormant';
    case 'system':
      return 'System / test';
    default:
      return 'Workspaces';
  }
}

export function workspaceStatus(workspace: Workspace) {
  if (workspace.type === 'archived') return 'Archived';
  if (isSystemWorkspace(workspace)) return 'System';
  if (isWorkspaceEmpty(workspace)) return 'Empty';
  if (workspaceCategory(workspace) === 'official') return 'Healthy';
  return 'Active';
}

export function workspaceOwnerLabel(workspace: Workspace) {
  return workspace.owner_display_name || workspace.owner_email || workspace.owner_id;
}

export function formatWorkspaceCount(count: number, singular: string, plural = `${singular}s`) {
  return `${count.toLocaleString()} ${count === 1 ? singular : plural}`;
}

export function formatBytes(bytes?: number | null) {
  const value = bytes ?? 0;
  if (value < 1024) return `${value} B`;
  const units = ['KB', 'MB', 'GB', 'TB'];
  let amount = value / 1024;
  let unitIndex = 0;
  while (amount >= 1024 && unitIndex < units.length - 1) {
    amount /= 1024;
    unitIndex += 1;
  }
  return `${amount >= 10 ? amount.toFixed(0) : amount.toFixed(1)} ${units[unitIndex]}`;
}

export function formatWorkspaceDate(value?: string | null) {
  if (!value) return '-';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '-';
  return date.toLocaleDateString();
}

export function sortWorkspaces(workspaces: Workspace[]) {
  const rank: Record<WorkspaceCategory, number> = {
    official: 0,
    operational: 1,
    personal: 2,
    dormant: 3,
    system: 4,
  };
  return [...workspaces].sort((a, b) => {
    const categoryDelta = rank[workspaceCategory(a)] - rank[workspaceCategory(b)];
    if (categoryDelta !== 0) return categoryDelta;
    const activityA = a.last_activity_at ? new Date(a.last_activity_at).getTime() : 0;
    const activityB = b.last_activity_at ? new Date(b.last_activity_at).getTime() : 0;
    if (activityA !== activityB) return activityB - activityA;
    return a.name.localeCompare(b.name);
  });
}
