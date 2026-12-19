"use client";

/**
 * The frame around every household screen.
 *
 *   Laptop and up (≥1024px): a sidebar on the left that can be collapsed to
 *   icons. The page content slides over to use the freed space.
 *
 *   Phones and tablets: the sidebar is hidden; a menu button in the top bar
 *   opens it as a drawer that slides in from the left.
 *
 * Links you have no permission for are hidden (the API would refuse them).
 */
import { useQuery } from "@tanstack/react-query";
import {
  Check,
  ChevronsUpDown,
  CircleUser,
  Eye,
  ShieldCheck,
  LogOut,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  Plus,
  TriangleAlert,
  Wallet,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useState } from "react";

import { isActive, visibleNav, type NavGroup } from "@/components/layout/nav";
import { HelpChat } from "@/components/layout/help-chat";
import { NotificationBell } from "@/components/layout/notification-bell";
import { TxnFormDialog } from "@/components/money/txn-form";
import { Button } from "@/components/ui/button";
import { Avatar } from "@/components/ui/avatar";
import { Dialog, DialogTrigger, SheetContent } from "@/components/ui/dialog";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Tooltip, TooltipProvider } from "@/components/ui/tooltip";
import { householdApi, type Household } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useHousehold } from "@/lib/household";
import { useSidebarCollapsed } from "@/lib/use-sidebar";
import { cn } from "@/lib/utils";

export function AppShell({ household, children }: { household: Household; children: React.ReactNode }) {
  const { can } = useHousehold();
  const [collapsed, setCollapsed] = useSidebarCollapsed();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const nav = visibleNav(can);
  const base = `/${household.id}`;

  return (
    <TooltipProvider delayDuration={200}>
      <div
        className="flex min-h-dvh flex-1 flex-col"
        style={
          {
            "--sb": collapsed ? "var(--sidebar-width-collapsed)" : "var(--sidebar-width)",
          } as React.CSSProperties
        }
      >
        <a
          href="#main"
          className="sr-only z-[60] rounded-md bg-primary px-4 py-2 text-primary-foreground focus:not-sr-only focus:fixed focus:top-2 focus:left-2"
        >
          Skip to content
        </a>

        {/* Desktop sidebar */}
        <aside
          aria-label="Main navigation"
          className="fixed inset-y-0 left-0 z-30 hidden w-(--sb) flex-col border-r bg-sidebar transition-[width] duration-200 ease-out lg:flex"
        >
          <Brand collapsed={collapsed} />
          <NavList groups={nav} base={base} collapsed={collapsed} />
          <div className="border-t p-3">
            <Tooltip content="Expand sidebar" disabled={!collapsed}>
              <button
                type="button"
                onClick={() => setCollapsed(!collapsed)}
                aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
                aria-expanded={!collapsed}
                className={cn(
                  "flex h-10 w-full items-center gap-3 rounded-md px-3 text-sm font-medium text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:ring-[3px] focus-visible:ring-ring/40 focus-visible:outline-none",
                  collapsed && "justify-center px-0",
                )}
              >
                {collapsed ? <PanelLeftOpen className="size-5" aria-hidden /> : <PanelLeftClose className="size-5" aria-hidden />}
                {!collapsed && "Collapse"}
              </button>
            </Tooltip>
          </div>
        </aside>

        {/* Phone and tablet drawer */}
        <Dialog open={drawerOpen} onOpenChange={setDrawerOpen}>
          <SheetContent title="Navigation" className="lg:hidden">
            <Brand collapsed={false} />
            <NavList groups={nav} base={base} collapsed={false} onNavigate={() => setDrawerOpen(false)} />
          </SheetContent>
        </Dialog>

        <div className="flex min-w-0 flex-1 flex-col transition-[padding] duration-200 ease-out lg:pl-(--sb)">
          <TopBar household={household} onMenu={() => setDrawerOpen(true)} />

          {household.support_until && (
            <div
              role="status"
              className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-info/20 bg-info-soft px-(--gutter) py-2.5 text-sm text-info"
            >
              <Eye className="size-4 shrink-0" aria-hidden />
              <span className="min-w-0 flex-1">
                Support mode: you are looking at this household read-only, with the Admin&apos;s permission, until{" "}
                {new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit", timeZone: "Asia/Kolkata" }).format(new Date(household.support_until))}
                . Every page you open is logged.
              </span>
              <Link href="/admin-console" className="font-semibold underline underline-offset-2">
                Back to console
              </Link>
            </div>
          )}

          {household.status !== "ACTIVE" && (
            <div
              role="status"
              className="flex items-start gap-2 border-b border-warning/20 bg-warning-soft px-(--gutter) py-2.5 text-sm text-warning"
            >
              <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden />
              {household.status === "DELETION_PENDING" ? (
                <span>
                  This household will be erased on{" "}
                  {household.deletion_scheduled_for &&
                    new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", year: "numeric" }).format(
                      new Date(household.deletion_scheduled_for),
                    )}
                  . Until then you can look and download, but nothing can be changed.{" "}
                  {can("household.manage") && (
                    <Link href={`/${household.id}/settings#household-data`} className="font-semibold underline underline-offset-2">
                      Cancel deletion
                    </Link>
                  )}
                </span>
              ) : (
                "This household is suspended. You can look, but nothing can be changed."
              )}
            </div>
          )}

          <main
            id="main"
            tabIndex={-1}
            className="mx-auto flex w-full max-w-(--content-max) min-w-0 flex-1 flex-col gap-(--section-gap) px-(--gutter) pt-(--section-gap) pb-16 outline-none"
          >
            {children}
          </main>
          <HelpChat householdId={household.id} />
        </div>
      </div>
    </TooltipProvider>
  );
}

function Brand({ collapsed }: { collapsed: boolean }) {
  return (
    <div className={cn("flex h-(--topbar-height) shrink-0 items-center gap-2.5 px-5", collapsed && "justify-center px-0")}>
      <span className="flex size-9 shrink-0 items-center justify-center rounded-md bg-primary text-primary-foreground shadow-card">
        <Wallet className="size-5" aria-hidden />
      </span>
      {!collapsed && <span className="truncate font-heading text-[17px] font-bold">Family Finance</span>}
    </div>
  );
}

function NavList({
  groups,
  base,
  collapsed,
  onNavigate,
}: {
  groups: NavGroup[];
  base: string;
  collapsed: boolean;
  onNavigate?: () => void;
}) {
  const pathname = usePathname();
  return (
    <nav className="no-scrollbar flex flex-1 flex-col gap-5 overflow-y-auto px-3 py-3">
      {groups.map((group) => (
        <div key={group.label} className="flex flex-col gap-0.5">
          {collapsed ? (
            <div className="mx-auto mb-1 h-px w-6 bg-border" aria-hidden />
          ) : (
            <div className="mb-1 px-3 text-[11px] font-semibold tracking-wider text-subtle-foreground uppercase">
              {group.label}
            </div>
          )}
          <ul className="flex flex-col gap-0.5">
            {group.items.map((item) => {
              const Icon = item.icon;
              const active = !item.soon && isActive(pathname, base, item.href);
              const itemClass = cn(
                "group flex h-10 items-center gap-3 rounded-md px-3 text-sm font-medium transition-colors",
                collapsed && "justify-center px-0",
              );
              const label = item.soon ? `${item.label} (coming soon)` : item.label;
              return (
                <li key={item.label}>
                  <Tooltip content={label} disabled={!collapsed}>
                    {item.soon ? (
                      <span aria-disabled className={cn(itemClass, "cursor-default text-subtle-foreground/70")}>
                        <Icon className="size-5 shrink-0" aria-hidden />
                        {collapsed ? (
                          <span className="sr-only">{label}</span>
                        ) : (
                          <>
                            <span className="truncate">{item.label}</span>
                            <span className="ml-auto rounded-full bg-muted px-2 py-0.5 text-[10px] font-semibold tracking-wide text-muted-foreground uppercase">
                              Soon
                            </span>
                          </>
                        )}
                      </span>
                    ) : (
                      <Link
                        href={`${base}${item.href}`}
                        onClick={onNavigate}
                        aria-current={active ? "page" : undefined}
                        className={cn(
                          itemClass,
                          "focus-visible:ring-[3px] focus-visible:ring-ring/40 focus-visible:outline-none",
                          active
                            ? "bg-accent text-accent-foreground shadow-[inset_3px_0_0_var(--primary)]"
                            : "text-sidebar-foreground hover:bg-muted hover:text-foreground",
                        )}
                      >
                        <Icon
                          className={cn("size-5 shrink-0", active ? "text-primary" : "text-subtle-foreground group-hover:text-foreground")}
                          aria-hidden
                        />
                        {collapsed ? <span className="sr-only">{item.label}</span> : <span className="truncate">{item.label}</span>}
                      </Link>
                    )}
                  </Tooltip>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </nav>
  );
}

function TopBar({ household, onMenu }: { household: Household; onMenu: () => void }) {
  const router = useRouter();
  const { user, logout } = useAuth();
  const mine = useQuery({ queryKey: ["households"], queryFn: householdApi.mine });
  const many = (mine.data?.length ?? 0) > 1;

  return (
    <header className="sticky top-0 z-20 flex h-(--topbar-height) shrink-0 items-center gap-2 border-b bg-background/85 px-(--gutter) backdrop-blur-md supports-[backdrop-filter]:bg-background/70 sm:gap-3">
      <button
        type="button"
        onClick={onMenu}
        aria-label="Open menu"
        className="-ml-2 flex size-11 shrink-0 items-center justify-center rounded-md text-foreground hover:bg-muted focus-visible:ring-[3px] focus-visible:ring-ring/40 focus-visible:outline-none lg:hidden"
      >
        <Menu className="size-6" aria-hidden />
      </button>

      {/* Household switcher */}
      <DropdownMenu>
        <DropdownMenuTrigger
          disabled={!many}
          className="flex min-w-0 items-center gap-2.5 rounded-md py-1.5 pr-2 pl-1.5 text-left transition-colors outline-none hover:bg-muted focus-visible:ring-[3px] focus-visible:ring-ring/40 disabled:hover:bg-transparent"
        >
          <Avatar name={household.name} size="sm" square />
          <span className="min-w-0">
            <span className="block text-[11px] leading-tight text-muted-foreground">Household</span>
            <span className="block truncate text-sm leading-tight font-semibold">{household.name}</span>
          </span>
          {many && <ChevronsUpDown className="size-4 shrink-0 text-muted-foreground" aria-hidden />}
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start">
          <DropdownMenuLabel>Switch household</DropdownMenuLabel>
          <DropdownMenuRadioGroup value={household.id} onValueChange={(id) => router.push(`/${id}`)}>
            {mine.data?.map((h) => (
              <DropdownMenuRadioItem key={h.id} value={h.id}>
                <Avatar name={h.name} size="sm" square />
                <span className="min-w-0 flex-1 truncate">{h.name}</span>
                {h.id === household.id && <Check className="size-4 text-primary" aria-hidden />}
              </DropdownMenuRadioItem>
            ))}
          </DropdownMenuRadioGroup>
        </DropdownMenuContent>
      </DropdownMenu>

      <div className="ml-auto flex items-center gap-1 sm:gap-2">
        <NotificationBell householdId={household.id} />
        <QuickAddExpense />
        {/* Account menu */}
        <DropdownMenu>
          <DropdownMenuTrigger
            aria-label="Account menu"
            className="flex items-center gap-2 rounded-full p-1 transition-colors outline-none hover:bg-muted focus-visible:ring-[3px] focus-visible:ring-ring/40 md:rounded-md md:py-1.5 md:pr-3 md:pl-1.5"
          >
            <Avatar name={user?.full_name ?? "?"} size="sm" />
            <span className="hidden max-w-40 truncate text-sm font-semibold md:block">{user?.full_name}</span>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <div className="flex items-center gap-3 px-2.5 py-2">
              <Avatar name={user?.full_name ?? "?"} />
              <div className="min-w-0">
                <div className="truncate text-sm font-semibold">{user?.full_name}</div>
                <div className="truncate text-xs text-muted-foreground">{user?.email}</div>
              </div>
            </div>
            <DropdownMenuSeparator />
            <DropdownMenuItem onSelect={() => router.push(`/${household.id}/profile`)}>
              <CircleUser aria-hidden /> My profile
            </DropdownMenuItem>
            {user?.is_platform_admin && (
              <DropdownMenuItem onSelect={() => router.push("/admin-console")}>
                <ShieldCheck aria-hidden /> Super Admin console
              </DropdownMenuItem>
            )}
            <DropdownMenuItem
              className="text-destructive data-[highlighted]:bg-destructive-soft [&_svg]:text-destructive"
              onSelect={async () => {
                await logout();
                router.replace("/login");
              }}
            >
              <LogOut aria-hidden /> Log out
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </header>
  );
}

/** The "+" on every screen: Quick Entry for a daily expense (design W3). */
function QuickAddExpense() {
  const { can } = useHousehold();
  const [open, setOpen] = useState(false);
  if (!can("expense.add")) return null;
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button size="sm" className="h-10 px-3 sm:px-4" aria-label="Add expense">
          <Plus aria-hidden /> <span className="hidden sm:inline">Add expense</span>
        </Button>
      </DialogTrigger>
      {open && <TxnFormDialog kind="expenses" txn={null} onDone={() => setOpen(false)} />}
    </Dialog>
  );
}
