"use client";

/** The bell in the top bar: in-app alerts (budget limits, overdue bills). */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, BellOff } from "lucide-react";
import { useRouter } from "next/navigation";

import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { notificationApi } from "@/lib/api";
import { formatDate } from "@/lib/household";
import { moneyKeys } from "@/lib/money";
import { cn } from "@/lib/utils";

export function NotificationBell({ householdId }: { householdId: string }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const key = moneyKeys.notifications(householdId);
  const list = useQuery({
    queryKey: key,
    queryFn: () => notificationApi.list(householdId),
    refetchInterval: 60_000,
  });
  const done = () => queryClient.invalidateQueries({ queryKey: key });
  const read = useMutation({ mutationFn: (id: string) => notificationApi.read(householdId, id), onSuccess: done });
  const readAll = useMutation({ mutationFn: () => notificationApi.readAll(householdId), onSuccess: done });
  const unread = list.data?.unread ?? 0;
  const items = list.data?.results ?? [];

  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"}
        className="relative flex size-10 items-center justify-center rounded-md text-foreground transition-colors outline-none hover:bg-muted focus-visible:ring-[3px] focus-visible:ring-ring/40"
      >
        <Bell className="size-5" aria-hidden />
        {unread > 0 && (
          <span
            className="absolute top-1 right-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-destructive px-1 text-[10px] leading-none font-bold text-white"
            aria-hidden
          >
            {unread > 9 ? "9+" : unread}
          </span>
        )}
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-[min(22rem,calc(100vw-1.5rem))]">
        <div className="flex items-center justify-between gap-2">
          <DropdownMenuLabel className="text-sm font-semibold text-foreground">Notifications</DropdownMenuLabel>
          {unread > 0 && (
            <button
              type="button"
              className="rounded px-2.5 py-1 text-xs font-semibold text-primary hover:underline focus-visible:ring-[3px] focus-visible:ring-ring/40 focus-visible:outline-none"
              onClick={() => readAll.mutate()}
            >
              Mark all read
            </button>
          )}
        </div>
        <DropdownMenuSeparator />
        {items.length === 0 ? (
          <div className="flex flex-col items-center gap-2 px-4 py-6 text-center text-sm text-muted-foreground">
            <BellOff className="size-5" aria-hidden />
            Nothing yet. Budget alerts and overdue bills show up here.
          </div>
        ) : (
          <div className="max-h-[min(24rem,60vh)] overflow-y-auto">
            {items.map((n) => (
              <DropdownMenuItem
                key={n.id}
                className="flex-col items-start gap-0.5 whitespace-normal"
                onSelect={() => {
                  if (!n.read_at) read.mutate(n.id);
                  if (n.link) router.push(`/${householdId}${n.link}`);
                }}
              >
                <span className="flex w-full items-start gap-2">
                  <span
                    className={cn("mt-1.5 size-2 shrink-0 rounded-full", n.read_at ? "bg-transparent" : "bg-primary")}
                    aria-hidden
                  />
                  <span className="min-w-0 flex-1">
                    <span className={cn("block text-sm", !n.read_at && "font-semibold")}>
                      {n.title}
                      {!n.read_at && <span className="sr-only"> (unread)</span>}
                    </span>
                    {n.body && <span className="block text-xs text-muted-foreground">{n.body}</span>}
                    <span className="block text-[11px] text-subtle-foreground">{formatDate(n.created_at)}</span>
                  </span>
                </span>
              </DropdownMenuItem>
            ))}
          </div>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
