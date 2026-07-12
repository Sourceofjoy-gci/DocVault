import { useCallback, useEffect, useMemo, useState } from 'react';
import { Bell, CheckCheck, Inbox } from 'lucide-react';
import { notificationsApi } from '../api/client';
import type { Notification } from '../types';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
import { Skeleton } from '@/components/ui/skeleton';

function formatDate(value: string) {
  return new Date(value).toLocaleString();
}

export default function NotificationsMenu() {
  const [open, setOpen] = useState(false);
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const [loading, setLoading] = useState(false);

  const unreadCount = useMemo(
    () => notifications.filter((notification) => !notification.is_read).length,
    [notifications]
  );

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const response = await notificationsApi.list();
      setNotifications(response.data || []);
    } catch {
      setNotifications([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleOpenChange = (nextOpen: boolean) => {
    setOpen(nextOpen);
    if (nextOpen) void load();
  };

  const markRead = async (id: string) => {
    await notificationsApi.markRead(id);
    setNotifications((current) =>
      current.map((notification) =>
        notification.id === id ? { ...notification, is_read: true, read_at: new Date().toISOString() } : notification
      )
    );
  };

  return (
    <DropdownMenu open={open} onOpenChange={handleOpenChange}>
      <DropdownMenuTrigger asChild>
        <Button
          variant="outline"
          size="icon-lg"
          className="relative sm:h-8 sm:w-auto sm:px-2.5"
          aria-label="Notifications"
        >
          <Bell data-icon="inline-start" />
          <span className="hidden sm:inline">Notifications</span>
          {unreadCount > 0 ? (
            <Badge className="absolute -right-1 -top-1 h-5 min-w-5 justify-center rounded-full px-1 text-xs sm:static sm:-mr-1 sm:ml-1">
              {unreadCount}
            </Badge>
          ) : null}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-80">
        <DropdownMenuLabel>Notifications</DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuGroup>
          <div className="max-h-96 overflow-auto p-2">
            {loading ? (
              <div className="flex flex-col gap-3 p-2" aria-label="Loading notifications">
                <Skeleton className="h-4 w-3/4" />
                <Skeleton className="h-4 w-full" />
                <Skeleton className="h-4 w-2/3" />
              </div>
            ) : notifications.length === 0 ? (
              <div className="flex flex-col items-center gap-2 px-4 py-8 text-center">
                <Inbox className="size-8 text-muted-foreground" aria-hidden="true" />
                <p className="text-sm font-medium">No notifications</p>
                <p className="text-xs text-muted-foreground">Important archive activity will appear here.</p>
              </div>
            ) : (
              <div className="flex flex-col gap-2">
                {notifications.map((notification) => (
                  <div key={notification.id} className="rounded-lg border bg-background p-3">
                    <div className="flex items-start gap-2">
                      <span
                        className={
                          notification.is_read
                            ? 'mt-1 size-2 rounded-full bg-muted'
                            : 'mt-1 size-2 rounded-full bg-primary'
                        }
                        aria-hidden="true"
                      />
                      <div className="min-w-0 flex-1">
                        <p className={notification.is_read ? 'text-sm text-muted-foreground' : 'text-sm font-medium'}>
                          {notification.message}
                        </p>
                        <p className="mt-1 text-xs text-muted-foreground">{formatDate(notification.created_at)}</p>
                        {!notification.is_read ? (
                          <Button
                            type="button"
                            variant="outline"
                            size="xs"
                            className="mt-2"
                            onClick={() => { void markRead(notification.id); }}
                          >
                            <CheckCheck data-icon="inline-start" />
                            Mark read
                          </Button>
                        ) : null}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </DropdownMenuGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
