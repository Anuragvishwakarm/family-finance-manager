"use client";

/**
 * Console overview: platform KPIs, 12-month growth charts, plan mix, what needs
 * attention and recent platform activity. Counts only: no family's money.
 */
import {
  Activity,
  ArrowRight,
  Building2,
  CircleAlert,
  Crown,
  CircleCheck,
  Table2,
  Trash2,
  UserPlus,
  Users,
} from "lucide-react";
import { useState } from "react";

import { activityLabel } from "@/components/activity-labels";
import { count, useAdminQuery } from "@/components/admin/console-tabs";
import { ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { adminApi, type AdminMetrics } from "@/lib/api";
import { formatDateTime } from "@/lib/household";
import { monthLabel } from "@/lib/money";
import { cn } from "@/lib/utils";

export type ConsoleTab = "overview" | "households" | "upgrades" | "users" | "plans" | "activity";

// Categorical slots 1-3 (validated, colour-blind safe), in fixed order.
const BLUE = "#257de0";
const ORANGE = "#f47230";
const AQUA = "#00b894";
const PLAN_COLOURS = [BLUE, ORANGE, AQUA, "#f2a600", "#6a4ce2"];

type Trend = AdminMetrics["trend"];

export function ConsoleOverview({ onOpen }: { onOpen: (tab: ConsoleTab) => void }) {
  const m = useAdminQuery(["metrics"], adminApi.metrics);
  const audit = useAdminQuery(["audit", 1], () => adminApi.audit(1));
  if (m.isError) return <ErrorState error={m.error} onRetry={() => m.refetch()} />;
  const d = m.data;
  const loading = m.isPending;

  return (
    <div className="flex flex-col gap-(--section-gap)">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <Kpi label="Users" icon={Users} loading={loading} value={d && count(d.users)}
          note={d && `+${count(d.signups_30d)} in 30 days`} good={!!d?.signups_30d} />
        <Kpi label="Households" icon={Building2} loading={loading} value={d && count(d.households)}
          note={d && `+${count(d.households_new_30d)} in 30 days`} good={!!d?.households_new_30d} />
        <Kpi label="Active households" icon={Activity} loading={loading} value={d && count(d.households_active_30d)}
          note={d && `${pct(d.households_active_30d, d.households)} added entries in 30 days`} />
        <Kpi label="Premium" icon={Crown} loading={loading} value={d && count(d.households_paid)}
          note={d && `${pct(d.households_paid, d.households)} of households`} />
        <Kpi label="Upgrades, 30 days" icon={CircleCheck} loading={loading}
          value={d && count(d.upgrades_approved_30d)}
          note={d && `${count(d.upgrades_pending)} waiting for a check`} />
        <Kpi label="Entries recorded" icon={Table2} loading={loading} value={d && count(d.transactions)}
          note="Number only, never amounts" />
      </div>

      <div className="grid gap-4 xl:grid-cols-3">
        <Card className="p-4 sm:p-5 xl:col-span-2">
          <BarChart
            title="Growth, last 12 months"
            subtitle="New sign-ups and new households each month"
            rows={d?.trend}
            loading={loading}
            series={[
              { key: "users", label: "New users", colour: BLUE },
              { key: "households", label: "New households", colour: ORANGE },
            ]}
          />
        </Card>
        <Card className="flex flex-col gap-4 p-4 sm:p-5">
          <Attention d={d} loading={loading} onOpen={onOpen} />
        </Card>
      </div>

      <div className="grid gap-4 xl:grid-cols-3">
        <Card className="p-4 sm:p-5 xl:col-span-2">
          <BarChart
            title="Usage, last 12 months"
            subtitle="Entries recorded by all households each month (counts only)"
            rows={d?.trend}
            loading={loading}
            series={[{ key: "entries", label: "Entries", colour: BLUE }]}
          />
        </Card>
        <Card className="p-4 sm:p-5">
          <PlanMix d={d} loading={loading} />
        </Card>
      </div>

      <Card className="p-0">
        <div className="flex items-center justify-between gap-2 border-b px-4 py-3 sm:px-5">
          <div>
            <h3 className="text-sm font-semibold">Recent platform activity</h3>
            <p className="text-xs text-muted-foreground">Sign-ups, logins and staff actions</p>
          </div>
          <Button variant="ghost" size="sm" onClick={() => onOpen("activity")}>
            View all <ArrowRight aria-hidden />
          </Button>
        </div>
        {audit.isPending ? (
          <div className="space-y-2 p-4">
            {[0, 1, 2].map((i) => (
              <Skeleton key={i} className="h-8" />
            ))}
          </div>
        ) : audit.isError ? (
          <p className="p-4 text-sm text-muted-foreground">Activity could not be loaded.</p>
        ) : audit.data.results.length === 0 ? (
          <p className="p-4 text-sm text-muted-foreground">Nothing yet.</p>
        ) : (
          <ul className="divide-y">
            {audit.data.results.slice(0, 6).map((r) => (
              <li key={r.id} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-0.5 px-4 py-2.5 text-sm sm:px-5">
                <span className="font-medium">{activityLabel(r.action)}</span>
                <span className="text-xs break-all text-muted-foreground">
                  {r.actor_email ?? "System"} · {formatDateTime(r.created_at)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}

function pct(part: number, whole: number) {
  return whole ? `${Math.round((part / whole) * 100)}%` : "0%";
}

function Kpi({
  label,
  value,
  note,
  icon: Icon,
  loading,
  good,
}: {
  label: string;
  value?: React.ReactNode;
  note?: React.ReactNode;
  icon: React.ComponentType<{ className?: string }>;
  loading: boolean;
  good?: boolean;
}) {
  return (
    <Card className="flex min-w-0 flex-col gap-2 p-4">
      <div className="flex items-center justify-between gap-2">
        <span className="truncate text-xs font-medium text-muted-foreground">{label}</span>
        <Icon className="size-4 shrink-0 text-muted-foreground" aria-hidden />
      </div>
      {loading ? (
        <Skeleton className="h-7 w-20" />
      ) : (
        <span className="truncate font-heading text-2xl font-bold tabular-nums">{value}</span>
      )}
      <span className={cn("text-xs", good ? "font-medium text-success" : "text-muted-foreground")}>{loading ? " " : note}</span>
    </Card>
  );
}

type Series = { key: "users" | "households" | "entries"; label: string; colour: string };

function BarChart({
  title,
  subtitle,
  rows,
  series,
  loading,
}: {
  title: string;
  subtitle: string;
  rows?: Trend;
  series: Series[];
  loading: boolean;
}) {
  const [table, setTable] = useState(false);
  const [hover, setHover] = useState<number | null>(null);
  const data = rows ?? [];
  const max = Math.max(1, ...data.flatMap((r) => series.map((s) => r[s.key])));
  const empty = data.every((r) => series.every((s) => r[s.key] === 0));
  const id = title.replace(/\W+/g, "-").toLowerCase();

  return (
    <section className="flex min-w-0 flex-col gap-3" aria-labelledby={id}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 id={id} className="text-sm font-semibold">{title}</h3>
          <p className="text-xs text-muted-foreground">{subtitle}</p>
        </div>
        <div className="flex items-center gap-3">
          {series.length > 1 && (
            <span className="flex items-center gap-3 text-xs text-muted-foreground">
              {series.map((s) => (
                <span key={s.key} className="flex items-center gap-1.5">
                  <span className="size-2.5 rounded-sm" style={{ backgroundColor: s.colour }} aria-hidden /> {s.label}
                </span>
              ))}
            </span>
          )}
          <Button size="sm" variant="ghost" className="-mr-2 h-8 px-2" aria-pressed={table} onClick={() => setTable((v) => !v)}>
            <Table2 aria-hidden /> <span className="sr-only sm:not-sr-only">{table ? "Chart" : "Table"}</span>
          </Button>
        </div>
      </div>
      {loading ? (
        <Skeleton className="h-48" />
      ) : empty ? (
        <p className="rounded-md border border-dashed p-4 text-sm text-muted-foreground">Nothing in the last 12 months yet.</p>
      ) : table ? (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <caption className="sr-only">{title}</caption>
            <thead>
              <tr className="border-b text-left text-xs text-muted-foreground">
                <th scope="col" className="py-1.5 font-medium">Month</th>
                {series.map((s) => (
                  <th key={s.key} scope="col" className="py-1.5 text-right font-medium">{s.label}</th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y">
              {data.map((r) => (
                <tr key={r.month}>
                  <th scope="row" className="py-1.5 text-left font-normal">{monthLabel(r.month, "short")}</th>
                  {series.map((s) => (
                    <td key={s.key} className="py-1.5 text-right tabular-nums">{count(r[s.key])}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="relative">
          <div className="flex">
            <div className="flex h-48 w-8 shrink-0 flex-col justify-between pr-1 text-right text-[10px] text-muted-foreground tabular-nums" aria-hidden>
              <span>{count(max)}</span>
              <span>{count(Math.round(max / 2))}</span>
              <span>0</span>
            </div>
            <div
              className="relative flex h-48 flex-1 items-stretch gap-1 border-b border-border pb-px sm:gap-1.5"
              role="img"
              aria-label={`${title}. Use the Table button to read the numbers.`}
            >
              <div className="pointer-events-none absolute inset-x-0 top-0 border-t border-dashed border-border" aria-hidden />
              <div className="pointer-events-none absolute inset-x-0 top-1/2 border-t border-dashed border-border" aria-hidden />
              {data.map((r, i) => (
                <div
                  key={r.month}
                  className={cn("relative flex flex-1 items-end justify-center gap-0.5 rounded-t-sm", hover === i && "bg-muted/70")}
                  onMouseEnter={() => setHover(i)}
                  onMouseLeave={() => setHover(null)}
                >
                  {series.map((s) => (
                    <span
                      key={s.key}
                      className={cn("rounded-t-[4px]", series.length > 1 ? "w-[40%] max-w-4" : "w-[60%] max-w-7")}
                      style={{ height: `${(r[s.key] / max) * 100}%`, minHeight: r[s.key] > 0 ? 2 : 0, backgroundColor: s.colour }}
                    />
                  ))}
                </div>
              ))}
            </div>
          </div>
          <div className="mt-1.5 ml-8 flex gap-1 sm:gap-1.5">
            {data.map((r, i) => (
              <span key={r.month} className={cn("flex-1 text-center text-[10px] text-muted-foreground", (data.length - 1 - i) % 2 && "max-sm:invisible")}>
                {monthLabel(r.month, "short").split(" ")[0]}
              </span>
            ))}
          </div>
          {hover !== null && data[hover] && (
            <div
              className="pointer-events-none absolute top-0 z-10 min-w-40 rounded-md border bg-popover p-2.5 text-xs shadow-raised"
              style={{ left: `calc(2rem + ${Math.min((hover / data.length) * 100, 62)}%)` }}
              role="status"
            >
              <div className="mb-1 font-semibold">{monthLabel(data[hover].month)}</div>
              {series.map((s) => (
                <div key={s.key} className="flex items-center justify-between gap-3">
                  <span className="flex items-center gap-1.5 text-muted-foreground">
                    <span className="size-2 rounded-sm" style={{ backgroundColor: s.colour }} aria-hidden /> {s.label}
                  </span>
                  <span className="font-semibold tabular-nums">{count(data[hover][s.key])}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </section>
  );
}

function PlanMix({ d, loading }: { d?: AdminMetrics; loading: boolean }) {
  const rows = Object.entries(d?.households_by_plan ?? {}).sort((a, b) => b[1] - a[1]);
  const total = rows.reduce((n, [, v]) => n + v, 0);
  return (
    <section className="flex flex-col gap-3" aria-labelledby="plan-mix">
      <div>
        <h3 id="plan-mix" className="text-sm font-semibold">Households by plan</h3>
        <p className="text-xs text-muted-foreground">Which plan each household is on today</p>
      </div>
      {loading ? (
        <Skeleton className="h-24" />
      ) : total === 0 ? (
        <p className="text-sm text-muted-foreground">No households yet.</p>
      ) : (
        <>
          <div className="flex h-3 gap-0.5 overflow-hidden rounded-full" role="img" aria-label="Share of households on each plan, listed below">
            {rows.map(([plan, n], i) => (
              <span key={plan} style={{ width: `${(n / total) * 100}%`, backgroundColor: PLAN_COLOURS[i % PLAN_COLOURS.length] }} />
            ))}
          </div>
          <ul className="flex flex-col gap-2">
            {rows.map(([plan, n], i) => (
              <li key={plan} className="flex items-center justify-between gap-3 text-sm">
                <span className="flex items-center gap-2">
                  <span className="size-2.5 rounded-sm" style={{ backgroundColor: PLAN_COLOURS[i % PLAN_COLOURS.length] }} aria-hidden />
                  {plan}
                </span>
                <span className="tabular-nums">
                  <span className="font-semibold">{count(n)}</span>{" "}
                  <span className="text-muted-foreground">({pct(n, total)})</span>
                </span>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}

function Attention({ d, loading, onOpen }: { d?: AdminMetrics; loading: boolean; onOpen: (tab: ConsoleTab) => void }) {
  const items = d
    ? [
        { n: d.upgrades_pending, label: "Upgrade payments to check", icon: Crown, tab: "upgrades" as const, tone: "text-info" },
        { n: d.households_suspended, label: "Suspended households", icon: CircleAlert, tab: "households" as const, tone: "text-warning" },
        { n: d.users_suspended, label: "Suspended users", icon: CircleAlert, tab: "users" as const, tone: "text-warning" },
        { n: d.households_deletion_pending, label: "Households waiting to be deleted", icon: Trash2, tab: "households" as const, tone: "text-destructive" },
        { n: d.users - d.users_verified, label: "Users who haven't verified their email", icon: UserPlus, tab: "users" as const, tone: "text-muted-foreground" },
      ]
    : [];
  const open = items.filter((i) => i.n > 0);
  return (
    <section className="flex flex-col gap-3" aria-labelledby="attention">
      <div>
        <h3 id="attention" className="text-sm font-semibold">Needs attention</h3>
        <p className="text-xs text-muted-foreground">Things waiting for staff</p>
      </div>
      {loading ? (
        <Skeleton className="h-32" />
      ) : open.length === 0 ? (
        <p className="rounded-md bg-success-soft p-3 text-sm text-success">All clear. Nothing is waiting.</p>
      ) : (
        <ul className="flex flex-col gap-1.5">
          {open.map((i) => (
            <li key={i.label}>
              <button
                type="button"
                onClick={() => onOpen(i.tab)}
                className="flex w-full items-center gap-3 rounded-md border px-3 py-2.5 text-left text-sm transition-colors hover:bg-muted focus-visible:ring-[3px] focus-visible:ring-ring/40 focus-visible:outline-none"
              >
                <i.icon className={cn("size-4 shrink-0", i.tone)} aria-hidden />
                <span className="min-w-0 flex-1">{i.label}</span>
                <span className="font-semibold tabular-nums">{count(i.n)}</span>
                <ArrowRight className="size-4 text-muted-foreground" aria-hidden />
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
