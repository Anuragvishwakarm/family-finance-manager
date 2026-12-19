"use client";

/**
 * Super Admin console (design 2.17).
 *
 * Only people with the platform flag can open it, and only after typing a
 * 6-digit code from an authenticator app (two-factor login). The console shows
 * metadata only: names, counts, plans and statuses. It never shows amounts.
 * To look inside a household, staff must ask, and the household Admin must say yes.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  Building2,
  ChevronRight,
  Crown,
  History,
  Layers,
  LayoutDashboard,
  LogOut,
  Menu,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Users,
  Wallet,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { AuthShell } from "@/components/auth-shell";
import { FormAlert, FormField } from "@/components/form-field";
import { errorMessage } from "@/components/error-text";
import { ConsoleOverview, type ConsoleTab } from "@/components/admin/console-overview";
import { ActivityTab, HouseholdsTab, PlansTab, UpgradesTab, UsersTab } from "@/components/admin/console-tabs";
import { Dialog, SheetContent } from "@/components/ui/dialog";
import { FullPageSpinner } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { adminApi, ApiError, setAccessToken } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";

const TABS = [
  { key: "overview", label: "Overview", icon: LayoutDashboard, hint: "Platform at a glance" },
  { key: "households", label: "Households", icon: Building2, hint: "Every family on the platform" },
  { key: "upgrades", label: "Upgrades", icon: Crown, hint: "Premium payments to check" },
  { key: "users", label: "Users", icon: Users, hint: "Everyone with an account" },
  { key: "plans", label: "Plans", icon: Layers, hint: "Limits and prices" },
  { key: "activity", label: "Activity", icon: History, hint: "Logins, sign-ups and staff actions" },
] as const;
type TabKey = ConsoleTab;

export default function AdminConsolePage() {
  const { user } = useAuth();
  // Any console call tells us whether the 2FA session is open.
  const gate = useQuery({ queryKey: ["admin", "metrics"], queryFn: adminApi.metrics, retry: false });

  if (!user?.is_platform_admin) return <NotAllowed />;
  if (gate.isPending) return <FullPageSpinner />;
  if (gate.error instanceof ApiError && gate.error.code === "admin_2fa_required") return <TwoFactorStep />;
  return <Console />;
}

function NotAllowed() {
  return (
    <AuthShell
      icon={<ShieldAlert className="size-10 text-muted-foreground" aria-hidden />}
      title="This page is for Family Finance staff"
      subtitle="Your account cannot open the Super Admin console."
    >
      <Button asChild variant="outline" size="lg">
        <Link href="/">Go to my households</Link>
      </Button>
    </AuthShell>
  );
}

/** Step 1 (first time): scan the QR code. Step 2 (every time): type the 6-digit code. */
function TwoFactorStep() {
  const queryClient = useQueryClient();
  const status = useQuery({ queryKey: ["admin", "2fa"], queryFn: adminApi.twoFactorStatus });
  const setup = useMutation({ mutationFn: adminApi.twoFactorSetup });
  const [code, setCode] = useState("");
  const verify = useMutation({
    mutationFn: () => adminApi.verify(code),
    onSuccess: ({ access }) => {
      setAccessToken(access); // this token carries the "admin session" mark for 60 minutes
      queryClient.invalidateQueries({ queryKey: ["admin"] });
    },
  });

  if (status.isPending) return <FullPageSpinner />;
  const needsSetup = status.data && !status.data.enabled;

  return (
    <AuthShell
      icon={<ShieldCheck className="size-10 text-primary" aria-hidden />}
      title={needsSetup ? "Set up two-factor login" : "Enter your 6-digit code"}
      subtitle={
        needsSetup
          ? "The Super Admin console needs a second step. Install an authenticator app (Google Authenticator, Microsoft Authenticator or similar), then scan this code."
          : "Open your authenticator app and type the code shown for Family Finance. The console stays open for 60 minutes."
      }
    >
      {needsSetup && !setup.data && (
        <Button size="lg" onClick={() => setup.mutate()} disabled={setup.isPending}>
          {setup.isPending ? "Making your code…" : "Show my QR code"}
        </Button>
      )}
      {setup.error && <FormAlert message={errorMessage(setup.error)} />}
      {setup.data && (
        <Card className="flex flex-col items-center gap-3 p-5">
          <div
            className="size-48 [&_svg]:size-full"
            role="img"
            aria-label="QR code for your authenticator app"
            dangerouslySetInnerHTML={{ __html: setup.data.qr_svg }}
          />
          <div className="text-center text-xs text-muted-foreground">
            Can&apos;t scan? Type this key instead:
            <code className="mt-1 block font-mono text-sm font-semibold tracking-wider break-all text-foreground">
              {setup.data.secret}
            </code>
          </div>
        </Card>
      )}
      {(!needsSetup || setup.data) && (
        <form
          className="flex flex-col gap-4"
          onSubmit={(e) => {
            e.preventDefault();
            verify.mutate();
          }}
        >
          <FormField id="code" label="6-digit code">
            <Input
              id="code"
              inputMode="numeric"
              autoComplete="one-time-code"
              maxLength={7}
              value={code}
              onChange={(e) => setCode(e.target.value.replace(/[^\d ]/g, ""))}
              className="font-mono text-lg tracking-[0.3em]"
              autoFocus
            />
          </FormField>
          {verify.error && <FormAlert message={errorMessage(verify.error)} />}
          <Button type="submit" size="lg" disabled={code.replace(/\s/g, "").length !== 6 || verify.isPending}>
            {verify.isPending ? "Checking…" : "Open the console"}
          </Button>
        </form>
      )}
      <Button asChild variant="ghost">
        <Link href="/">
          <ArrowLeft aria-hidden /> Back to my households
        </Link>
      </Button>
    </AuthShell>
  );
}

function Console() {
  const [tab, setTab] = useState<TabKey>("overview");
  const [menu, setMenu] = useState(false);
  const queryClient = useQueryClient();
  const metrics = useQuery({ queryKey: ["admin", "metrics"], queryFn: adminApi.metrics, retry: false });
  const pending = metrics.data?.upgrades_pending ?? 0;
  const current = TABS.find((t) => t.key === tab)!;
  const open = (t: TabKey) => {
    setTab(t);
    setMenu(false);
    window.scrollTo({ top: 0 });
  };

  return (
    <div className="flex min-h-dvh bg-muted/40">
      {/* Sidebar: always on laptops, a slide-in menu on phones and tablets. */}
      <aside className="sticky top-0 hidden h-dvh w-64 shrink-0 border-r bg-slate-950 text-slate-200 lg:flex lg:flex-col">
        <ConsoleNav tab={tab} pending={pending} onOpen={open} />
      </aside>
      <Dialog open={menu} onOpenChange={setMenu}>
        <SheetContent title="Console menu" className="bg-slate-950 text-slate-200">
          <ConsoleNav tab={tab} pending={pending} onOpen={open} />
        </SheetContent>
      </Dialog>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-(--topbar-height) shrink-0 items-center gap-3 border-b bg-background/90 px-(--gutter) backdrop-blur-md">
          <Button variant="ghost" size="icon-sm" className="lg:hidden" aria-label="Open menu" onClick={() => setMenu(true)}>
            <Menu aria-hidden />
          </Button>
          <div className="min-w-0">
            <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
              <span>Super Admin</span>
              <ChevronRight className="size-3" aria-hidden />
              <span>{current.label}</span>
            </div>
            <h1 className="truncate font-heading text-lg leading-tight font-bold">{current.label}</h1>
          </div>
          <div className="ml-auto flex items-center gap-2">
            <span className="hidden items-center gap-1.5 rounded-full bg-success-soft px-2.5 py-1 text-xs font-medium text-success sm:flex">
              <ShieldCheck className="size-3.5" aria-hidden /> Secure session
            </span>
            <Button
              variant="outline"
              size="sm"
              aria-label="Refresh"
              disabled={metrics.isFetching}
              onClick={() => queryClient.invalidateQueries({ queryKey: ["admin"] })}
            >
              <RefreshCw className={cn(metrics.isFetching && "animate-spin")} aria-hidden />
              <span className="hidden sm:inline">Refresh</span>
            </Button>
          </div>
        </header>

        <main
          id="console-panel"
          aria-label={current.label}
          className="mx-auto flex w-full max-w-[90rem] min-w-0 flex-1 flex-col gap-(--section-gap) px-(--gutter) pt-(--section-gap) pb-16"
        >
          {tab === "overview" && <ConsoleOverview onOpen={open} />}
          {tab === "households" && <HouseholdsTab />}
          {tab === "upgrades" && <UpgradesTab />}
          {tab === "users" && <UsersTab />}
          {tab === "plans" && <PlansTab />}
          {tab === "activity" && <ActivityTab />}
        </main>
      </div>
    </div>
  );
}

function ConsoleNav({ tab, pending, onOpen }: { tab: TabKey; pending: number; onOpen: (t: TabKey) => void }) {
  const router = useRouter();
  const { user, logout } = useAuth();
  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-3 px-5 py-5">
        <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-primary text-white">
          <Wallet className="size-5" aria-hidden />
        </span>
        <div className="min-w-0">
          <div className="truncate font-heading text-[15px] font-bold text-white">Family Finance</div>
          <div className="text-[11px] font-semibold tracking-wider text-teal-300 uppercase">Super Admin</div>
        </div>
      </div>
      <nav aria-label="Console sections" className="flex-1 overflow-y-auto px-3">
        <ul className="flex flex-col gap-0.5">
          {TABS.map((t) => (
            <li key={t.key}>
              <button
                type="button"
                aria-current={tab === t.key ? "page" : undefined}
                onClick={() => onOpen(t.key)}
                className={cn(
                  "flex min-h-11 w-full items-center gap-3 rounded-md px-3 text-left text-sm font-medium transition-colors outline-none focus-visible:ring-[3px] focus-visible:ring-teal-400/50",
                  tab === t.key ? "bg-white/10 text-white" : "text-slate-400 hover:bg-white/5 hover:text-white",
                )}
              >
                <t.icon className="size-[18px] shrink-0" aria-hidden />
                <span className="flex-1">{t.label}</span>
                {t.key === "upgrades" && pending > 0 && (
                  <span className="rounded-full bg-orange-500 px-2 py-0.5 text-[11px] font-bold text-white tabular-nums" aria-label={`${pending} waiting`}>
                    {pending}
                  </span>
                )}
              </button>
            </li>
          ))}
        </ul>
      </nav>
      <div className="border-t border-white/10 p-3">
        <div className="mb-2 px-2 text-xs break-all text-slate-400">{user?.email}</div>
        <Link
          href="/"
          className="flex min-h-10 items-center gap-3 rounded-md px-3 text-sm text-slate-300 hover:bg-white/5 hover:text-white focus-visible:ring-[3px] focus-visible:ring-teal-400/50 focus-visible:outline-none"
        >
          <ArrowLeft className="size-4" aria-hidden /> My households
        </Link>
        <button
          type="button"
          onClick={async () => {
            await logout();
            router.replace("/login");
          }}
          className="flex min-h-10 w-full items-center gap-3 rounded-md px-3 text-sm text-slate-300 hover:bg-white/5 hover:text-white focus-visible:ring-[3px] focus-visible:ring-teal-400/50 focus-visible:outline-none"
        >
          <LogOut className="size-4" aria-hidden /> Log out
        </button>
      </div>
    </div>
  );
}
