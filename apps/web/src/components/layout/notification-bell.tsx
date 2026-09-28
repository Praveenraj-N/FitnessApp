"use client";

import { Award, Bell, CalendarClock, CreditCard, Dumbbell, Scale, Trophy, Utensils } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";

import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  type Notification,
  useNotificationActions,
  useNotifications,
  useUnreadCount,
} from "@/lib/api/notifications";
import { cn } from "@/lib/utils";

const ICONS: Record<Notification["type"], typeof Bell> = {
  meal_reminder: Utensils,
  workout_reminder: Dumbbell,
  weigh_in_reminder: Scale,
  pr: Trophy,
  achievement: Award,
  subscription: CreditCard,
};

const relative = new Intl.RelativeTimeFormat("en-IN", { numeric: "auto" });

function ago(iso: string): string {
  const minutes = Math.round((new Date(iso).getTime() - Date.now()) / 60_000);
  if (minutes > -60) return relative.format(minutes, "minute");
  const hours = Math.round(minutes / 60);
  if (hours > -24) return relative.format(hours, "hour");
  return relative.format(Math.round(hours / 24), "day");
}

export function NotificationBell({ className }: { className?: string }) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const unread = useUnreadCount().data?.unread ?? 0;
  const list = useNotifications(open);
  const { markRead, markAllRead } = useNotificationActions();

  function openItem(n: Notification) {
    if (!n.read) markRead.mutate(n.id);
    if (n.link) router.push(n.link);
  }

  return (
    <DropdownMenu open={open} onOpenChange={setOpen}>
      <DropdownMenuTrigger
        className={cn(
          "relative flex size-9 items-center justify-center rounded-lg text-muted-foreground outline-none hover:bg-muted hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50",
          className,
        )}
        aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"}
      >
        <Bell className="size-5" aria-hidden />
        {unread > 0 && (
          <span
            aria-hidden
            className="absolute top-1 right-1 flex min-w-4 items-center justify-center rounded-full bg-primary px-1 text-[0.65rem] leading-4 font-semibold text-primary-foreground"
          >
            {unread > 9 ? "9+" : unread}
          </span>
        )}
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-80">
        <DropdownMenuGroup>
          <DropdownMenuLabel className="text-sm font-semibold text-foreground">
            Notifications
          </DropdownMenuLabel>
        </DropdownMenuGroup>
        <DropdownMenuSeparator />
        {list.isPending ? (
          <p className="px-2 py-6 text-center text-sm text-muted-foreground">Loading…</p>
        ) : list.error ? (
          <p className="px-2 py-6 text-center text-sm">Couldn&apos;t load notifications. Try again.</p>
        ) : list.data.items.length === 0 ? (
          <div className="grid justify-items-center gap-1 px-2 py-6 text-center">
            <CalendarClock className="size-6 text-muted-foreground" aria-hidden />
            <p className="text-sm font-semibold">Nothing yet</p>
            <p className="text-xs text-muted-foreground">Reminders, records and achievements show up here.</p>
          </div>
        ) : (
          list.data.items.map((n) => {
            const Icon = ICONS[n.type];
            return (
              <DropdownMenuItem key={n.id} onClick={() => openItem(n)} className="items-start gap-3 py-2">
                <Icon className="mt-0.5 size-4 shrink-0 text-primary" aria-hidden />
                <span className="grid min-w-0 gap-0.5">
                  <span className={cn("text-sm", !n.read && "font-semibold")}>
                    {n.title}
                    {!n.read && <span className="sr-only"> (unread)</span>}
                  </span>
                  <span className="text-xs whitespace-normal text-muted-foreground">{n.body}</span>
                  <span className="text-xs text-muted-foreground">{ago(n.created_at)}</span>
                </span>
                {!n.read && (
                  <span aria-hidden className="mt-1.5 ml-auto size-2 shrink-0 rounded-full bg-primary" />
                )}
              </DropdownMenuItem>
            );
          })
        )}
        <DropdownMenuSeparator />
        {unread > 0 && (
          <DropdownMenuItem onClick={() => markAllRead.mutate()}>Mark all as read</DropdownMenuItem>
        )}
        <DropdownMenuItem onClick={() => router.push("/settings/notifications")}>
          Notification settings
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
