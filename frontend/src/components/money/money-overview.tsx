"use client";

/**
 * The dashboard's money section (design 2.3): this month's income, expenses,
 * net savings and regular vs extra, where the money went, a six-month trend
 * and the latest entries. Every number comes from the server's shared
 * calculation service, so it always matches the lists and (later) reports.
 */
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ArrowRight, ChevronLeft, ChevronRight, EyeOff, ReceiptText, Table2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { moneyApi, type BreakdownRow, type DashboardSummary, type TrendRow, type TxnPage } from "@/lib/api";
import { useHousehold } from "@/lib/household";
import {
  categoryIcon,
  formatINR,
  formatINRCompact,
  monthLabel,
  monthRange,
  moneyKeys,
  shiftMonth,
  shortDate,
  todayISO,
  txnLabel,
} from "@/lib/money";
import { cn } from "@/lib/utils";

/* Chart colours: validated pair (CVD-safe, see dataviz palette slots 3 and 2). */
const INCOME_COLOUR = "#00b894";
const EXPENSE_COLOUR = "#f47230";

export const recentKey = (householdId: string) => moneyKeys.list(householdId, "transactions", { page_size: 5 });
export const recentQuery = (householdId: string) => ({
  queryKey: recentKey(householdId),
  queryFn: () => moneyApi.list(householdId, "transactions", { page_size: 5 }),
});

export function MoneyOverview() {
  const { householdId, household } = useHousehold();
  const base = `/${householdId}`;
  const thisMonth = monthRange(todayISO(household?.timezone)).from;
  const [month, setMonth] = useState(thisMonth);
  const { from, to } = monthRange(month);

  const summary = useQuery({
    queryKey: moneyKeys.summary(householdId, from, to),
    queryFn: () => moneyApi.summary(householdId, from, to),
    placeholderData: keepPreviousData,
  });
  const breakdown = useQuery({
    queryKey: moneyKeys.breakdown(householdId, from, to),
    queryFn: () => moneyApi.breakdown(householdId, from, to),
    placeholderData: keepPreviousData,
  });
  const trend = useQuery({ queryKey: moneyKeys.trend(householdId), queryFn: () => moneyApi.trend(householdId, 6) });
  const recent = useQuery(recentQuery(householdId));

  return (
    <>
      <Card>
        <CardHeader className="flex-wrap gap-y-2">
          <div>
            <CardTitle>Money overview</CardTitle>
            <CardDescription>
              {month === thisMonth ? "This month" : monthLabel(month)}, compared with the month before
            </CardDescription>
          </div>
          <div className="flex items-center gap-1" role="group" aria-label="Month">
            <Button size="icon-sm" variant="outline" aria-label="Previous month" onClick={() => setMonth(shiftMonth(month, -1))}>
              <ChevronLeft aria-hidden />
            </Button>
            <span className="min-w-32 text-center text-sm font-semibold" aria-live="polite">
              {monthLabel(month, "short")}
            </span>
            <Button
              size="icon-sm"
              variant="outline"
              aria-label="Next month"
              disabled={month >= thisMonth}
              onClick={() => setMonth(shiftMonth(month, 1))}
            >
              <ChevronRight aria-hidden />
            </Button>
          </div>
        </CardHeader>
        <div className="flex flex-col gap-5 px-4 pt-1 pb-5 sm:px-5">
          {summary.isError ? (
            <ErrorState error={summary.error} onRetry={() => summary.refetch()} />
          ) : (
            <Totals data={summary.data} />
          )}
          {summary.data?.some_personal_hidden && (
            <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
              <EyeOff className="size-3.5" aria-hidden /> Some personal entries by other members are hidden and not counted here.
            </p>
          )}
          <div className="grid min-w-0 gap-6 @container lg:grid-cols-2">
            <Breakdown rows={breakdown.data} loading={breakdown.isPending} expensesHref={`${base}/expenses`} />
            <Trend rows={trend.data} loading={trend.isPending} />
          </div>
        </div>
      </Card>

      <RecentEntries data={recent.data} loading={recent.isPending} href={`${base}/transactions`} />
    </>
  );
}

function change(now: string, before: string) {
  const a = Number(now);
  const b = Number(before);
  if (!b) return null;
  return Math.round(((a - b) / Math.abs(b)) * 100);
}

function Totals({ data }: { data?: DashboardSummary }) {
  const loading = !data;
  const tiles = [
    data?.can_see_income !== false && {
      label: "Income",
      value: data?.income,
      delta: data && change(data.income, data.previous.income),
      goodWhenUp: true,
    },
    data?.can_see_expenses !== false && {
      label: "Expenses",
      value: data?.expense,
      delta: data && change(data.expense, data.previous.expense),
      goodWhenUp: false,
    },
    data?.can_see_income !== false &&
      data?.can_see_expenses !== false && {
        label: "Net savings",
        value: data?.net_savings,
        delta: null,
        hint:
          data && Number(data.debt_reduced) > 0
            ? `Plus ${formatINR(data.debt_reduced, { whole: true })} of loans repaid`
            : data && (Number(data.support_in) > 0 || Number(data.support_out) > 0)
              ? `Includes family money: +${formatINR(data.support_in, { whole: true })} / −${formatINR(data.support_out, { whole: true })}`
              : data && Number(data.income) > 0
              ? `${Math.round((Number(data.net_savings) / Number(data.income)) * 100)}% of income saved`
              : undefined,
      },
  ].filter((t) => !!t);
  const regular = Number(data?.regular ?? 0);
  const extra = Number(data?.extra ?? 0);
  const spent = regular + extra;

  return (
    <div className="grid grid-cols-2 gap-2.5 sm:gap-3 md:grid-cols-4">
      {tiles.map((t) => (
        <div key={t.label} className="flex min-w-0 flex-col gap-1 rounded-md border bg-muted/30 p-3.5">
          <span className="text-sm text-muted-foreground">{t.label}</span>
          {loading ? (
            <Skeleton className="h-7 w-24" />
          ) : (
            <span
              className={cn(
                "font-heading text-xl font-bold tabular-nums",
                t.label === "Net savings" && Number(t.value) < 0 && "text-destructive",
              )}
            >
              {formatINR(t.value, { whole: true })}
            </span>
          )}
          {"hint" in t && t.hint ? (
            <span className="text-xs text-muted-foreground">{t.hint}</span>
          ) : t.delta !== null && t.delta !== undefined ? (
            <span
              className={cn(
                "text-xs font-medium",
                t.delta === 0 ? "text-muted-foreground" : (t.delta > 0) === t.goodWhenUp ? "text-success" : "text-destructive",
              )}
            >
              {t.delta > 0 ? "▲" : t.delta < 0 ? "▼" : ""} {Math.abs(t.delta)}% vs last month
            </span>
          ) : (
            <span className="text-xs text-muted-foreground">{loading ? "" : "No data last month"}</span>
          )}
        </div>
      ))}
      {data?.can_see_expenses !== false && (
        <div className="flex min-w-0 flex-col gap-2 rounded-md border bg-muted/30 p-3.5">
          <span className="text-sm text-muted-foreground">Regular vs extra</span>
          {loading ? (
            <Skeleton className="h-7 w-24" />
          ) : spent === 0 ? (
            <span className="text-sm text-muted-foreground">No spending yet</span>
          ) : (
            <>
              <div className="flex h-2.5 overflow-hidden rounded-full bg-muted" aria-hidden>
                <div className="h-full bg-primary" style={{ width: `${(regular / spent) * 100}%` }} />
                <div className="h-full border-l-2 border-card bg-primary/35" style={{ width: `${(extra / spent) * 100}%` }} />
              </div>
              <dl className="grid grid-cols-2 gap-1 text-xs">
                <div>
                  <dt className="flex items-center gap-1 text-muted-foreground"><span className="size-2 rounded-sm bg-primary" aria-hidden /> Regular</dt>
                  <dd className="font-semibold tabular-nums">{formatINR(regular, { whole: true })}</dd>
                </div>
                <div>
                  <dt className="flex items-center gap-1 text-muted-foreground"><span className="size-2 rounded-sm bg-primary/35" aria-hidden /> Extra</dt>
                  <dd className="font-semibold tabular-nums">{formatINR(extra, { whole: true })}</dd>
                </div>
              </dl>
            </>
          )}
        </div>
      )}
    </div>
  );
}

/** Where the money went: one bar per top-level category, one hue (it is magnitude, not identity). */
function Breakdown({ rows, loading, expensesHref }: { rows?: BreakdownRow[]; loading: boolean; expensesHref: string }) {
  const top = (rows ?? []).slice(0, 6);
  const rest = (rows ?? []).slice(6).reduce((sum, r) => sum + Number(r.amount), 0);
  const max = Math.max(1, ...top.map((r) => Number(r.amount)), rest);
  return (
    <section className="flex min-w-0 flex-col gap-3" aria-labelledby="breakdown-title">
      <h3 id="breakdown-title" className="text-sm font-semibold">
        Where the money went
      </h3>
      {loading ? (
        <div className="flex flex-col gap-3">
          {[0, 1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-8" />
          ))}
        </div>
      ) : top.length === 0 ? (
        <div className="flex flex-col items-start gap-2 rounded-md border border-dashed p-4 text-sm text-muted-foreground">
          <ReceiptText className="size-5 text-primary" aria-hidden />
          No expenses in this month yet.
          <Link href={expensesHref} className="font-semibold text-primary hover:underline">
            Go to expenses
          </Link>
        </div>
      ) : (
        <ul className="flex flex-col gap-2.5">
          {[...top, ...(rest > 0 ? [{ category_id: "other", name: "Everything else", icon: "", colour: "", amount: String(rest), count: 0 }] : [])].map((r) => {
            const Icon = categoryIcon(r.icon);
            return (
              <li key={r.category_id} className="grid grid-cols-[1.75rem_minmax(0,1fr)_auto] items-center gap-x-2.5 gap-y-1" title={`${r.name}: ${formatINR(r.amount)}`}>
                <Icon className="size-4 justify-self-center text-muted-foreground" aria-hidden />
                <span className="truncate text-sm">{r.name}</span>
                <span className="text-sm font-semibold tabular-nums">{formatINR(r.amount, { whole: true })}</span>
                <span className="col-start-2 col-end-4 h-2 overflow-hidden rounded-full bg-muted" aria-hidden>
                  <span className="block h-full rounded-full bg-primary" style={{ width: `${(Number(r.amount) / max) * 100}%` }} />
                </span>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

/** Six months of income and expenses as grouped bars, with hover details and a table view. */
function Trend({ rows, loading }: { rows?: TrendRow[]; loading: boolean }) {
  const [table, setTable] = useState(false);
  const [hover, setHover] = useState<number | null>(null);
  const data = rows ?? [];
  const max = Math.max(1, ...data.flatMap((r) => [Number(r.income), Number(r.expense)]));
  const empty = data.every((r) => Number(r.income) === 0 && Number(r.expense) === 0);

  return (
    <section className="flex min-w-0 flex-col gap-3" aria-labelledby="trend-title">
      <div className="flex items-center justify-between gap-2">
        <h3 id="trend-title" className="text-sm font-semibold">
          Last 6 months
        </h3>
        <div className="flex items-center gap-3">
          <Legend />
          <Button size="sm" variant="ghost" className="-mr-2 h-8 px-2" aria-pressed={table} onClick={() => setTable((v) => !v)}>
            <Table2 aria-hidden /> <span className="sr-only sm:not-sr-only">{table ? "Chart" : "Table"}</span>
          </Button>
        </div>
      </div>
      {loading ? (
        <Skeleton className="h-44" />
      ) : table || empty ? (
        empty ? (
          <p className="rounded-md border border-dashed p-4 text-sm text-muted-foreground">Nothing recorded in the last six months yet.</p>
        ) : (
          <TrendTable rows={data} />
        )
      ) : (
        <div className="relative">
          <div className="flex h-44 items-stretch gap-1.5 border-b border-border pb-px" role="img" aria-label="Income and expenses for the last six months. Use the Table button to read the numbers.">
            {data.map((r, i) => (
              <div
                key={r.month}
                className={cn("relative flex flex-1 items-end justify-center gap-0.5 rounded-t-sm", hover === i && "bg-muted/70")}
                onMouseEnter={() => setHover(i)}
                onMouseLeave={() => setHover(null)}
              >
                {[
                  [r.income, INCOME_COLOUR],
                  [r.expense, EXPENSE_COLOUR],
                ].map(([value, colour]) => (
                  <span
                    key={colour}
                    className="w-[38%] max-w-5 rounded-t-[4px]"
                    style={{ height: `${(Number(value) / max) * 100}%`, minHeight: Number(value) > 0 ? 2 : 0, backgroundColor: colour }}
                  />
                ))}
              </div>
            ))}
          </div>
          <div className="mt-1.5 flex gap-1.5">
            {data.map((r) => (
              <span key={r.month} className="flex-1 text-center text-[11px] text-muted-foreground">
                {monthLabel(r.month, "short").split(" ")[0]}
              </span>
            ))}
          </div>
          {hover !== null && data[hover] && (
            <div
              className="pointer-events-none absolute top-0 z-10 min-w-40 rounded-md border bg-popover p-2.5 text-xs shadow-raised"
              style={{ left: `${Math.min((hover / data.length) * 100, 55)}%` }}
              role="status"
            >
              <div className="mb-1 font-semibold">{monthLabel(data[hover].month)}</div>
              <Row colour={INCOME_COLOUR} label="Income" value={data[hover].income} />
              <Row colour={EXPENSE_COLOUR} label="Expenses" value={data[hover].expense} />
            </div>
          )}
          <p className="sr-only">Peak month value {formatINRCompact(max)}.</p>
        </div>
      )}
    </section>
  );
}

function Legend() {
  return (
    <span className="flex items-center gap-3 text-xs text-muted-foreground">
      <span className="flex items-center gap-1.5">
        <span className="size-2.5 rounded-sm" style={{ backgroundColor: INCOME_COLOUR }} aria-hidden /> Income
      </span>
      <span className="flex items-center gap-1.5">
        <span className="size-2.5 rounded-sm" style={{ backgroundColor: EXPENSE_COLOUR }} aria-hidden /> Expenses
      </span>
    </span>
  );
}

function Row({ colour, label, value }: { colour: string; label: string; value: string }) {
  return (
    <div className="flex items-center justify-between gap-3">
      <span className="flex items-center gap-1.5 text-muted-foreground">
        <span className="size-2 rounded-sm" style={{ backgroundColor: colour }} aria-hidden /> {label}
      </span>
      <span className="font-semibold tabular-nums">{formatINR(value, { whole: true })}</span>
    </div>
  );
}

function TrendTable({ rows }: { rows: TrendRow[] }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <caption className="sr-only">Income and expenses by month</caption>
        <thead>
          <tr className="border-b text-left text-xs text-muted-foreground">
            <th scope="col" className="py-1.5 font-medium">Month</th>
            <th scope="col" className="py-1.5 text-right font-medium">Income</th>
            <th scope="col" className="py-1.5 text-right font-medium">Expenses</th>
          </tr>
        </thead>
        <tbody className="divide-y">
          {rows.map((r) => (
            <tr key={r.month}>
              <th scope="row" className="py-1.5 text-left font-normal">{monthLabel(r.month, "short")}</th>
              <td className="py-1.5 text-right tabular-nums">{formatINR(r.income, { whole: true })}</td>
              <td className="py-1.5 text-right tabular-nums">{formatINR(r.expense, { whole: true })}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function RecentEntries({ data, loading, href }: { data?: TxnPage; loading: boolean; href: string }) {
  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>Recent entries</CardTitle>
          <CardDescription>The latest income and expenses</CardDescription>
        </div>
        <Button variant="ghost" size="sm" asChild className="-mr-2">
          <Link href={href}>
            View all <ArrowRight aria-hidden />
          </Link>
        </Button>
      </CardHeader>
      {loading ? (
        <div className="flex flex-col gap-2 p-5">
          <Skeleton className="h-10" />
          <Skeleton className="h-10" />
        </div>
      ) : !data || data.results.length === 0 ? (
        <p className="px-5 pt-2 pb-5 text-sm text-muted-foreground">
          Nothing yet. Use <strong className="font-semibold text-foreground">Add expense</strong> at the top of any screen.
        </p>
      ) : (
        <ul className="divide-y border-t">
          {data.results.map((t) => {
            const Icon = categoryIcon(t.category?.icon ?? "landmark");
            return (
              <li key={t.id} className="flex items-center gap-3 px-4 py-3 sm:px-5">
                <span className="flex size-9 shrink-0 items-center justify-center rounded-md bg-muted" aria-hidden>
                  <Icon className="size-[18px]" style={{ color: t.category?.colour || undefined }} />
                </span>
                <div className="min-w-0 flex-1">
                  <div className="truncate text-sm font-semibold">{t.description || t.subcategory?.name || txnLabel(t)}</div>
                  <div className="truncate text-xs text-muted-foreground">
                    {txnLabel(t)} · {shortDate(t.txn_date)}
                    {t.created_by_name && ` · ${t.created_by_name}`}
                  </div>
                </div>
                <span className={cn("text-sm font-semibold whitespace-nowrap tabular-nums", t.direction === 1 && "text-success")}>
                  {t.direction === 1 ? "+" : "−"}
                  {formatINR(t.amount)}
                </span>
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}
