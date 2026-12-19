"use client";

/**
 * Budgets: a spending limit for a month or a financial year, overall and per
 * category, with progress bars and a "budget vs actual" history.
 */
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, Copy, Pencil, PiggyBank, Plus, Trash2 } from "lucide-react";
import { useState } from "react";

import { ConfirmDialog } from "@/components/confirm-dialog";
import { DataTable } from "@/components/data-table";
import { InlineError } from "@/components/error-text";
import { FormField, FormGrid } from "@/components/form-field";
import { PageHeader, Section } from "@/components/layout/page-header";
import { BudgetMeter, BudgetStatusText } from "@/components/money/budget-meter";
import { EmptyState, ErrorState, ListSkeleton } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  Dialog,
  DialogBody,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { ApiError, budgetApi, moneyApi, type Budget, type BudgetProgress } from "@/lib/api";
import { useHousehold } from "@/lib/household";
import { categoryIcon, categoryTree, formatINR, monthLabel, monthRange, moneyKeys, shiftMonth, todayISO } from "@/lib/money";
import { cn } from "@/lib/utils";

type Kind = "MONTH" | "YEAR";

/** First day of the financial year containing `iso` (FY starts in month `fyMonth`). */
function fyStart(iso: string, fyMonth: number) {
  const [y, m] = iso.split("-").map(Number);
  const year = m >= fyMonth ? y : y - 1;
  return `${year}-${String(fyMonth).padStart(2, "0")}-01`;
}

function periodLabel(kind: Kind, start: string) {
  if (kind === "MONTH") return monthLabel(start);
  const y = Number(start.slice(0, 4));
  return start.slice(5, 7) === "01" ? String(y) : `FY ${y}-${String(y + 1).slice(2)}`;
}

export default function BudgetsPage() {
  const { householdId, household, can } = useHousehold();
  const fyMonth = household?.fy_start_month ?? 4;
  const today = todayISO(household?.timezone);
  const [kind, setKind] = useState<Kind>("MONTH");
  const [anchor, setAnchor] = useState(monthRange(today).from);
  const [editing, setEditing] = useState<Budget | "new" | null>(null);
  const manage = can("budget.manage");

  const start = kind === "MONTH" ? anchor : fyStart(anchor, fyMonth);
  const step = kind === "MONTH" ? 1 : 12;
  const current = useQuery({
    queryKey: moneyKeys.budget(householdId, kind, start),
    queryFn: () => budgetApi.current(householdId, kind, start),
    placeholderData: keepPreviousData,
  });
  const all = useQuery({
    queryKey: [...moneyKeys.budget(householdId, kind, "list")],
    queryFn: () => budgetApi.list(householdId, kind),
  });
  const previous = (all.data?.results ?? [])
    .filter((b) => b.period_start < start)
    .sort((a, b) => b.period_start.localeCompare(a.period_start))[0];

  const refresh = useRefresh();
  const copy = useMutation({
    mutationFn: (source: Budget) => budgetApi.copy(householdId, source.id, start),
    onSuccess: refresh,
  });
  const remove = useMutation({
    mutationFn: (b: Budget) => budgetApi.remove(householdId, b.id),
    onSuccess: refresh,
  });

  const budget = current.data?.budget;
  const progress = current.data?.progress;

  return (
    <>
      <PageHeader
        title="Budgets"
        description="Set a spending limit for the month or the financial year. You get an alert when spending reaches your warning levels."
        actions={
          manage &&
          budget && (
            <>
              <ConfirmDialog
                trigger={
                  <Button variant="outline">
                    <Trash2 aria-hidden /> Delete
                  </Button>
                }
                title={`Delete the ${budget.label} budget?`}
                description="Your expenses stay as they are. Only the limits are removed."
                confirmLabel="Delete budget"
                pendingLabel="Deleting…"
                isPending={remove.isPending}
                error={remove.error}
                onConfirm={() => remove.mutateAsync(budget)}
              />
              <Button onClick={() => setEditing(budget)}>
                <Pencil aria-hidden /> Edit budget
              </Button>
            </>
          )
        }
      />

      <Card className="flex flex-wrap items-center gap-2 p-3 sm:p-4">
        <div className="inline-flex rounded-md border bg-card p-1" role="tablist" aria-label="Budget period">
          {(["MONTH", "YEAR"] as const).map((k) => (
            <button
              key={k}
              role="tab"
              aria-selected={kind === k}
              onClick={() => setKind(k)}
              className={cn(
                "min-h-9 rounded px-3 text-sm font-semibold transition-colors focus-visible:ring-[3px] focus-visible:ring-ring/40 focus-visible:outline-none",
                kind === k ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground",
              )}
            >
              {k === "MONTH" ? "Monthly" : "Financial year"}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-1" role="group" aria-label="Period">
          <Button size="icon-sm" variant="outline" aria-label="Previous period" onClick={() => setAnchor(shiftMonth(anchor, -step))}>
            <ChevronLeft aria-hidden />
          </Button>
          <span className="min-w-36 text-center font-heading text-sm font-semibold" aria-live="polite">
            {periodLabel(kind, start)}
          </span>
          <Button size="icon-sm" variant="outline" aria-label="Next period" onClick={() => setAnchor(shiftMonth(anchor, step))}>
            <ChevronRight aria-hidden />
          </Button>
        </div>
      </Card>

      {current.isPending ? (
        <Card>
          <ListSkeleton />
        </Card>
      ) : current.isError ? (
        <Card className="p-4 sm:p-5">
          <ErrorState error={current.error} onRetry={() => current.refetch()} />
        </Card>
      ) : !budget || !progress ? (
        <Card>
          <EmptyState
            icon={PiggyBank}
            title={`No budget for ${periodLabel(kind, start)}`}
            description="A budget is a limit you set in advance, like ₹40,000 for the month with ₹12,000 for groceries."
            action={
              manage && (
                <div className="flex flex-wrap justify-center gap-2">
                  {previous && (
                    <Button variant="outline" disabled={copy.isPending} onClick={() => copy.mutate(previous)}>
                      <Copy aria-hidden /> {copy.isPending ? "Copying…" : `Copy ${previous.label}`}
                    </Button>
                  )}
                  <Button onClick={() => setEditing("new")}>
                    <Plus aria-hidden /> Create budget
                  </Button>
                </div>
              )
            }
          />
          <div className="px-5 pb-5">
            <InlineError error={copy.error} />
          </div>
        </Card>
      ) : (
        <BudgetProgressView progress={progress} />
      )}

      {kind === "MONTH" && <CompareSection />}

      <Dialog open={editing !== null} onOpenChange={(o) => !o && setEditing(null)}>
        {editing && (
          <BudgetForm
            key={editing === "new" ? `new-${start}` : editing.id}
            budget={editing === "new" ? null : editing}
            kind={kind}
            start={start}
            onDone={() => setEditing(null)}
          />
        )}
      </Dialog>
    </>
  );
}

function useRefresh() {
  const { householdId } = useHousehold();
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: moneyKeys.all(householdId) });
}

function BudgetProgressView({ progress }: { progress: BudgetProgress }) {
  const o = progress.overall;
  const over = Number(o.remaining) < 0;
  return (
    <>
      <Card className="flex flex-col gap-4 p-4 sm:p-5">
        <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-2">
          <div className="min-w-0">
            <div className="text-sm font-medium text-muted-foreground">
              {o.is_sum_of_lines ? "Total of category limits" : "Overall limit"}
            </div>
            <div className="font-heading text-2xl font-semibold tabular-nums sm:text-3xl">
              {formatINR(o.actual, { whole: true })}
              <span className="text-base font-medium text-muted-foreground"> of {formatINR(o.amount, { whole: true })}</span>
            </div>
          </div>
          <div className="flex flex-col items-start gap-1 sm:items-end">
            <BudgetStatusText status={o.status} percent={o.percent} />
            <span className="text-sm text-muted-foreground tabular-nums">
              {over ? `${formatINR(-Number(o.remaining), { whole: true })} over` : `${formatINR(o.remaining, { whole: true })} left`}
            </span>
          </div>
        </div>
        <BudgetMeter percent={o.percent} status={o.status} label="Overall budget used" />
        <p className="text-xs text-muted-foreground">
          {o.percent}% used. Counts every expense of the household in this period, including personal ones.
          {o.is_sum_of_lines ? "" : ` All expenses: ${formatINR(progress.total_expenses, { whole: true })}.`}
        </p>
      </Card>

      {progress.lines.length > 0 && (
        <Section title="By category">
          <Card className="overflow-hidden">
            <ul className="divide-y">
              {progress.lines.map((line) => {
                const Icon = categoryIcon(line.category.icon);
                const lineOver = Number(line.remaining) < 0;
                return (
                  <li key={line.id} className="flex flex-col gap-2 px-4 py-3 sm:px-5">
                    <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                      <span className="flex size-8 shrink-0 items-center justify-center rounded-md bg-muted" aria-hidden>
                        <Icon className="size-4" style={{ color: line.category.colour || undefined }} />
                      </span>
                      <span className="min-w-0 flex-1 truncate font-semibold">{line.category.name}</span>
                      <span className="text-sm whitespace-nowrap tabular-nums">
                        {formatINR(line.actual, { whole: true })}
                        <span className="text-muted-foreground"> / {formatINR(line.amount, { whole: true })}</span>
                      </span>
                    </div>
                    <BudgetMeter percent={line.percent} status={line.status} label={`${line.category.name} budget used`} />
                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
                      <BudgetStatusText status={line.status} percent={line.percent} />
                      <span className="tabular-nums">
                        {line.percent}% ·{" "}
                        {lineOver
                          ? `${formatINR(-Number(line.remaining), { whole: true })} over`
                          : `${formatINR(line.remaining, { whole: true })} left`}
                      </span>
                    </div>
                  </li>
                );
              })}
            </ul>
          </Card>
        </Section>
      )}
    </>
  );
}

function CompareSection() {
  const { householdId } = useHousehold();
  const compare = useQuery({
    queryKey: moneyKeys.budgetCompare(householdId),
    queryFn: () => budgetApi.compare(householdId, 6),
  });
  return (
    <Section title="Budget vs actual" description="Your monthly budgets over the last six months.">
      <Card className="overflow-hidden">
        {compare.isPending ? (
          <ListSkeleton rows={3} />
        ) : compare.isError ? (
          <div className="p-4 sm:p-5">
            <ErrorState error={compare.error} onRetry={() => compare.refetch()} />
          </div>
        ) : compare.data.length === 0 ? (
          <p className="p-5 text-sm text-muted-foreground">No monthly budgets in the last six months yet.</p>
        ) : (
          <DataTable
            caption="Budget vs actual, last six months"
            rows={compare.data}
            rowKey={(r) => r.period_start}
            columns={[
              { key: "month", header: "Month", cell: (r) => <span className="font-semibold whitespace-nowrap">{r.label}</span> },
              { key: "budget", header: "Budget", align: "right", cell: (r) => <span className="tabular-nums">{formatINR(r.budget, { whole: true })}</span> },
              { key: "actual", header: "Spent", align: "right", cell: (r) => <span className="tabular-nums">{formatINR(r.actual, { whole: true })}</span> },
              {
                key: "used",
                header: "Used",
                cell: (r) => (
                  <div className="flex min-w-40 items-center gap-3">
                    <BudgetMeter percent={r.percent} status={r.status} label={`${r.label} budget used`} />
                    <span className="w-12 shrink-0 text-right text-sm tabular-nums">{r.percent}%</span>
                  </div>
                ),
              },
              { key: "status", header: "Status", hideBelow: "lg", cell: (r) => <BudgetStatusText status={r.status} percent={r.percent} /> },
            ]}
            mobileRow={(r) => (
              <div className="flex flex-col gap-2">
                <div className="flex items-center justify-between gap-3">
                  <span className="font-semibold">{r.label}</span>
                  <span className="text-sm tabular-nums">
                    {formatINR(r.actual, { whole: true })}
                    <span className="text-muted-foreground"> / {formatINR(r.budget, { whole: true })}</span>
                  </span>
                </div>
                <BudgetMeter percent={r.percent} status={r.status} label={`${r.label} budget used`} />
                <div className="flex justify-between text-xs text-muted-foreground">
                  <BudgetStatusText status={r.status} percent={r.percent} />
                  <span className="tabular-nums">{r.percent}%</span>
                </div>
              </div>
            )}
          />
        )}
      </Card>
    </Section>
  );
}

function BudgetForm({ budget, kind, start, onDone }: { budget: Budget | null; kind: Kind; start: string; onDone: () => void }) {
  const { householdId } = useHousehold();
  const refresh = useRefresh();
  const categories = useQuery({
    queryKey: [...moneyKeys.categories(householdId), "EXPENSE"],
    queryFn: () => moneyApi.categories(householdId, { kind: "EXPENSE" }),
  });
  const tree = categoryTree(categories.data ?? []);
  const [overall, setOverall] = useState(budget?.overall_amount ? String(Number(budget.overall_amount)) : "");
  const [amounts, setAmounts] = useState<Record<string, string>>(() =>
    Object.fromEntries((budget?.lines ?? []).map((l) => [l.category_id, String(Number(l.amount))])),
  );
  const topIds = new Set(tree.map((c) => c.id));
  const linesTotal = Object.values(amounts).reduce((sum, v) => sum + (Number(v) || 0), 0);

  const save = useMutation({
    mutationFn: () => {
      // Keep any sub-category limits set elsewhere; replace the top-level ones from this form.
      const kept = (budget?.lines ?? []).filter((l) => !topIds.has(l.category_id));
      const lines = [
        ...kept.map((l) => ({ category_id: l.category_id, amount: l.amount })),
        ...Object.entries(amounts)
          .filter(([id, v]) => topIds.has(id) && Number(v) > 0)
          .map(([category_id, amount]) => ({ category_id, amount })),
      ];
      const body = { overall_amount: overall || null, lines };
      return budget
        ? budgetApi.update(householdId, budget.id, body)
        : budgetApi.create(householdId, { ...body, period_type: kind, period_start: start });
    },
    onSuccess: () => {
      refresh();
      onDone();
    },
  });
  const fields = save.error instanceof ApiError ? save.error.fields : {};
  const fieldError = (n: string) => {
    const v = fields[n]?.[0];
    return typeof v === "string" ? v : undefined;
  };
  const generalError = save.error instanceof ApiError && fieldError("overall_amount") ? null : save.error;
  const money = (v: string) => v.replace(/[^\d.]/g, "");

  return (
    <DialogContent size="lg">
      <form
        className="flex min-h-0 flex-1 flex-col"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate();
        }}
      >
        <DialogHeader>
          <DialogTitle>{budget ? `Edit ${budget.label} budget` : `Budget for ${periodLabel(kind, start)}`}</DialogTitle>
          <DialogDescription>
            Set an overall limit, limits for some categories, or both. Leave a box empty for no limit.
          </DialogDescription>
        </DialogHeader>
        <DialogBody className="flex flex-col gap-5">
          <FormField
            id="budget-overall"
            label="Overall limit (₹)"
            optional
            error={fieldError("overall_amount")}
            hint={
              linesTotal > 0
                ? `Category limits add up to ${formatINR(linesTotal, { whole: true })}. Without an overall limit, that total is used.`
                : "The most the household wants to spend in this period."
            }
          >
            <Input id="budget-overall" inputMode="decimal" value={overall} onChange={(e) => setOverall(money(e.target.value))} />
          </FormField>
          <fieldset className="flex flex-col gap-3">
            <legend className="mb-2 text-sm font-semibold">Category limits (₹)</legend>
            {categories.isPending ? (
              <ListSkeleton rows={3} />
            ) : (
              <FormGrid>
                {tree.map((c) => {
                  const Icon = categoryIcon(c.icon);
                  return (
                    <div key={c.id} className="flex min-w-0 items-center gap-3">
                      <span className="flex size-8 shrink-0 items-center justify-center rounded-md bg-muted" aria-hidden>
                        <Icon className="size-4" style={{ color: c.colour || undefined }} />
                      </span>
                      <label htmlFor={`line-${c.id}`} className="min-w-0 flex-1 truncate text-sm font-medium">
                        {c.name}
                      </label>
                      <Input
                        id={`line-${c.id}`}
                        inputMode="decimal"
                        className="w-28 shrink-0 text-right"
                        placeholder="No limit"
                        value={amounts[c.id] ?? ""}
                        onChange={(e) => setAmounts({ ...amounts, [c.id]: money(e.target.value) })}
                      />
                    </div>
                  );
                })}
              </FormGrid>
            )}
          </fieldset>
          <InlineError error={generalError} />
        </DialogBody>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onDone}>
            Cancel
          </Button>
          <Button type="submit" disabled={save.isPending}>
            {save.isPending ? "Saving…" : "Save budget"}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  );
}
