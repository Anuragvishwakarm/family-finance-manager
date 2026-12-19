"use client";

/** Dashboard side cards: this month's bills and this month's budget. */
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, ArrowRight } from "lucide-react";
import Link from "next/link";

import { BudgetMeter, BudgetStatusText } from "@/components/money/budget-meter";
import { SpentBar } from "@/components/money/project-bits";
import { ErrorState, ListSkeleton } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { billApi, budgetApi, loanApi, projectApi, recurringApi, supportApi } from "@/lib/api";
import { useHousehold } from "@/lib/household";
import { formatINR, monthLabel, monthRange, moneyKeys, shortDate, todayISO } from "@/lib/money";

export function BillsCard() {
  const { householdId } = useHousehold();
  const base = `/${householdId}`;
  const summary = useQuery({ queryKey: moneyKeys.billSummary(householdId), queryFn: () => billApi.summary(householdId) });
  const s = summary.data;
  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>Bills this month</CardTitle>
          {s && <CardDescription>{monthLabel(s.month)}</CardDescription>}
        </div>
        <Button variant="ghost" size="sm" asChild className="-mr-2">
          <Link href={`${base}/bills`}>
            Open <ArrowRight aria-hidden />
          </Link>
        </Button>
      </CardHeader>
      <CardContent className="flex flex-col gap-3 text-sm">
        {summary.isPending ? (
          <ListSkeleton rows={2} />
        ) : summary.isError ? (
          <ErrorState error={summary.error} onRetry={() => summary.refetch()} />
        ) : s!.count === 0 ? (
          <p className="text-muted-foreground">
            No bills yet. Add your electricity, Wi-Fi or mobile bill once and it comes back every month.
          </p>
        ) : (
          <>
            <div className="flex items-baseline justify-between gap-3">
              <span className="text-muted-foreground">Paid</span>
              <span className="font-heading text-lg font-semibold tabular-nums">
                {formatINR(s!.paid, { whole: true })}
                <span className="text-sm font-medium text-muted-foreground"> of {formatINR(s!.total, { whole: true })}</span>
              </span>
            </div>
            <div className="flex flex-wrap gap-x-4 gap-y-1 text-muted-foreground">
              <span>{s!.paid_count} paid</span>
              <span>{s!.due_count} due</span>
              {s!.overdue_count > 0 && (
                <span className="inline-flex items-center gap-1 font-semibold text-destructive">
                  <AlertTriangle className="size-3.5" aria-hidden /> {s!.overdue_count} overdue
                </span>
              )}
            </div>
            {s!.next_due && (
              <p className="rounded-md bg-muted px-3 py-2">
                Next: <span className="font-semibold">{s!.next_due.account.provider_name}</span>,{" "}
                {formatINR(s!.next_due.remaining, { whole: true })} on {shortDate(s!.next_due.due_date)}
              </p>
            )}
          </>
        )}
      </CardContent>
    </Card>
  );
}

export function BudgetCard() {
  const { householdId, household, can } = useHousehold();
  const base = `/${householdId}`;
  const start = monthRange(todayISO(household?.timezone)).from;
  const current = useQuery({
    queryKey: moneyKeys.budget(householdId, "MONTH", start),
    queryFn: () => budgetApi.current(householdId, "MONTH", start),
  });
  const p = current.data?.progress;
  const watch = p?.lines.filter((l) => l.status !== "OK").slice(0, 3) ?? [];
  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>Budget</CardTitle>
          <CardDescription>{monthLabel(start)}</CardDescription>
        </div>
        <Button variant="ghost" size="sm" asChild className="-mr-2">
          <Link href={`${base}/budgets`}>
            Open <ArrowRight aria-hidden />
          </Link>
        </Button>
      </CardHeader>
      <CardContent className="flex flex-col gap-3 text-sm">
        {current.isPending ? (
          <ListSkeleton rows={2} />
        ) : current.isError ? (
          <ErrorState error={current.error} onRetry={() => current.refetch()} />
        ) : !p ? (
          <p className="text-muted-foreground">
            No budget for this month.{" "}
            {can("budget.manage") && (
              <Link className="font-semibold text-primary hover:underline" href={`${base}/budgets`}>
                Set one
              </Link>
            )}
          </p>
        ) : (
          <>
            <div className="flex items-baseline justify-between gap-3">
              <span className="font-heading text-lg font-semibold tabular-nums">
                {formatINR(p.overall.actual, { whole: true })}
                <span className="text-sm font-medium text-muted-foreground"> of {formatINR(p.overall.amount, { whole: true })}</span>
              </span>
              <span className="tabular-nums text-muted-foreground">{p.overall.percent}%</span>
            </div>
            <BudgetMeter percent={p.overall.percent} status={p.overall.status} label="Monthly budget used" />
            <BudgetStatusText status={p.overall.status} percent={p.overall.percent} />
            {watch.length > 0 && (
              <ul className="flex flex-col gap-1 border-t pt-3">
                {watch.map((l) => (
                  <li key={l.id} className="flex items-center justify-between gap-2">
                    <span className="truncate">{l.category.name}</span>
                    <BudgetStatusText status={l.status} percent={l.percent} />
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
      </CardContent>
    </Card>
  );
}

export function LoansCard() {
  const { householdId } = useHousehold();
  const base = `/${householdId}`;
  const summary = useQuery({ queryKey: moneyKeys.loanSummary(householdId), queryFn: () => loanApi.summary(householdId) });
  const s = summary.data;
  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>Loans & EMI</CardTitle>
          {s && s.active_count > 0 && (
            <CardDescription>
              {s.active_count} active loan{s.active_count === 1 ? "" : "s"}
            </CardDescription>
          )}
        </div>
        <Button variant="ghost" size="sm" asChild className="-mr-2">
          <Link href={`${base}/loans`}>
            Open <ArrowRight aria-hidden />
          </Link>
        </Button>
      </CardHeader>
      <CardContent className="flex flex-col gap-3 text-sm">
        {summary.isPending ? (
          <ListSkeleton rows={2} />
        ) : summary.isError ? (
          <ErrorState error={summary.error} onRetry={() => summary.refetch()} />
        ) : s!.active_count === 0 ? (
          <p className="text-muted-foreground">No active loans. Add a home, car or personal loan to track EMIs and interest.</p>
        ) : (
          <>
            <div className="flex items-baseline justify-between gap-3">
              <span className="text-muted-foreground">Still owed</span>
              <span className="font-heading text-lg font-semibold tabular-nums">{formatINR(s!.outstanding, { whole: true })}</span>
            </div>
            <div className="flex items-baseline justify-between gap-3">
              <span className="text-muted-foreground">EMIs this month</span>
              <span className="tabular-nums">
                {formatINR(s!.paid_this_month, { whole: true })}
                <span className="text-muted-foreground"> of {formatINR(s!.emi_this_month, { whole: true })} paid</span>
              </span>
            </div>
            {s!.overdue_count > 0 && (
              <span className="inline-flex items-center gap-1 font-semibold text-destructive">
                <AlertTriangle className="size-3.5" aria-hidden /> {s!.overdue_count} EMI{s!.overdue_count > 1 ? "s" : ""} overdue
              </span>
            )}
            {s!.next_due && (
              <Link href={`${base}/loans/${s!.next_due.loan_id}`} className="rounded-md bg-muted px-3 py-2 hover:bg-accent">
                Next: <span className="font-semibold">{s!.next_due.loan}</span>, {formatINR(s!.next_due.amount, { whole: true })} on{" "}
                {shortDate(s!.next_due.due_date)}
              </Link>
            )}
          </>
        )}
      </CardContent>
    </Card>
  );
}

export function SupportCard() {
  const { householdId, household } = useHousehold();
  const base = `/${householdId}`;
  const { from, to } = monthRange(todayISO(household?.timezone));
  const summary = useQuery({ queryKey: moneyKeys.supportSummary(householdId, from, to), queryFn: () => supportApi.summary(householdId, from, to) });
  const s = summary.data;
  const empty = s && Number(s.received) === 0 && Number(s.sent) === 0 && s.pending_count === 0;
  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>Family support</CardTitle>
          <CardDescription>This month</CardDescription>
        </div>
        <Button variant="ghost" size="sm" asChild className="-mr-2">
          <Link href={`${base}/support`}>
            Open <ArrowRight aria-hidden />
          </Link>
        </Button>
      </CardHeader>
      <CardContent className="flex flex-col gap-3 text-sm">
        {summary.isPending ? (
          <ListSkeleton rows={2} />
        ) : summary.isError ? (
          <ErrorState error={summary.error} onRetry={() => summary.refetch()} />
        ) : empty ? (
          <p className="text-muted-foreground">Nothing yet this month. Record money from your children or sent to parents.</p>
        ) : (
          <>
            <div className="flex items-baseline justify-between gap-3">
              <span className="text-muted-foreground">Received</span>
              <span className="font-heading text-lg font-semibold tabular-nums">{formatINR(s!.received, { whole: true })}</span>
            </div>
            <div className="flex items-baseline justify-between gap-3">
              <span className="text-muted-foreground">Sent</span>
              <span className="tabular-nums">{formatINR(s!.sent, { whole: true })}</span>
            </div>
            {s!.pending_count > 0 && (
              <Link href={`${base}/support`} className="rounded-md bg-muted px-3 py-2 hover:bg-accent">
                <span className="font-semibold">{formatINR(s!.pending_inbound, { whole: true })}</span> on its way: confirm when it arrives
              </Link>
            )}
          </>
        )}
      </CardContent>
    </Card>
  );
}

export function ProjectsCard() {
  const { householdId } = useHousehold();
  const base = `/${householdId}`;
  const projects = useQuery({ queryKey: moneyKeys.projects(householdId, "active"), queryFn: () => projectApi.list(householdId, "active") });
  const rows = projects.data ?? [];
  if (projects.isSuccess && rows.length === 0) return null;
  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>Home projects</CardTitle>
          {rows.length > 0 && <CardDescription>{rows.length} active</CardDescription>}
        </div>
        <Button variant="ghost" size="sm" asChild className="-mr-2">
          <Link href={`${base}/projects`}>
            Open <ArrowRight aria-hidden />
          </Link>
        </Button>
      </CardHeader>
      <CardContent className="flex flex-col gap-4 text-sm">
        {projects.isPending ? (
          <ListSkeleton rows={2} />
        ) : projects.isError ? (
          <ErrorState error={projects.error} onRetry={() => projects.refetch()} />
        ) : (
          rows.slice(0, 3).map((p) => (
            <Link key={p.id} href={`${base}/projects/${p.id}`} className="flex flex-col gap-1.5 rounded-md hover:bg-muted/50">
              <span className="flex items-baseline justify-between gap-3">
                <span className="truncate font-medium">{p.name}</span>
                <span className="shrink-0 tabular-nums">
                  {formatINR(p.figures.actual, { whole: true })}
                  <span className="text-muted-foreground"> of {formatINR(p.figures.estimate, { whole: true })}</span>
                </span>
              </span>
              <SpentBar percent={p.figures.percent} over={p.figures.over_budget} label={`${p.name} spent`} />
            </Link>
          ))
        )}
      </CardContent>
    </Card>
  );
}

/** Repeating payments waiting to be confirmed (design: "upcoming payments" on the dashboard). */
export function UpcomingCard() {
  const { householdId, household } = useHousehold();
  const base = `/${householdId}`;
  const today = todayISO(household?.timezone);
  const upcoming = useQuery({ queryKey: moneyKeys.upcoming(householdId), queryFn: () => recurringApi.upcoming(householdId) });
  const rows = (upcoming.data ?? []).filter((r) => r.frequency !== "DAILY" || r.due_date <= today);
  if (upcoming.isSuccess && rows.length === 0) return null;
  const late = rows.filter((r) => r.due_date < today).length;
  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>Coming up</CardTitle>
          <CardDescription>{late ? `${late} late, waiting for you` : "Repeating payments, next 35 days"}</CardDescription>
        </div>
        <Button variant="ghost" size="sm" asChild className="-mr-2">
          <Link href={`${base}/recurring`}>
            Open <ArrowRight aria-hidden />
          </Link>
        </Button>
      </CardHeader>
      <CardContent className="flex flex-col gap-2.5 text-sm">
        {upcoming.isPending ? (
          <ListSkeleton rows={2} />
        ) : upcoming.isError ? (
          <ErrorState error={upcoming.error} onRetry={() => upcoming.refetch()} />
        ) : (
          rows.slice(0, 4).map((r) => (
            <Link
              key={r.id}
              href={`${base}/recurring?item=${r.id}`}
              className="-mx-2 flex items-baseline justify-between gap-3 rounded-md px-2 py-1 hover:bg-muted"
            >
              <span className="min-w-0 truncate">
                {r.description}
                <span className={r.due_date < today ? "ml-1.5 text-xs font-medium text-warning" : "ml-1.5 text-xs text-muted-foreground"}>
                  {r.due_date === today ? "today" : shortDate(r.due_date)}
                </span>
              </span>
              <span className="shrink-0 tabular-nums">
                {r.target_type === "INCOME" ? "+" : ""}
                {formatINR(r.expected_amount, { whole: true })}
              </span>
            </Link>
          ))
        )}
      </CardContent>
    </Card>
  );
}
