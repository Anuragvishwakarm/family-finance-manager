"use client";

/**
 * Repeating payments (design 2.14, W7). Rules on one side, what is due on the
 * other. Upcoming items are reminders only: they count as money once confirmed.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlarmClock, ArrowDownLeft, ArrowUpRight, Ban, Check, MoreHorizontal, Pause, Pencil, Play, Plus, Repeat, X } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";

import { DataTable } from "@/components/data-table";
import { InlineError } from "@/components/error-text";
import { PageHeader, Section } from "@/components/layout/page-header";
import { ConfirmItemDialog, RuleDialog, RuleStatusBadge } from "@/components/money/recurring-forms";
import { StatCard } from "@/components/stat-card";
import { EmptyState, ErrorState, ListSkeleton } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog, DialogBody, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { recurringApi, type RecurringRule, type UpcomingItem } from "@/lib/api";
import { useHousehold } from "@/lib/household";
import { formatINR, moneyKeys, shortDate, todayISO } from "@/lib/money";
import { cn } from "@/lib/utils";

type Open = { kind: "rule"; rule: RecurringRule | null } | { kind: "confirm"; id: string } | null;

export default function RecurringPage() {
  return (
    <Suspense fallback={<ListSkeleton />}>
      <Recurring />
    </Suspense>
  );
}

function addDays(iso: string, days: number) {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d + days)).toISOString().slice(0, 10);
}

function Recurring() {
  const { householdId, household, can } = useHousehold();
  const params = useSearchParams();
  const today = todayISO(household?.timezone);
  const linked = params.get("item");
  const [open, setOpen] = useState<Open>(linked ? { kind: "confirm", id: linked } : null);

  const rules = useQuery({ queryKey: moneyKeys.rules(householdId), queryFn: () => recurringApi.rules(householdId) });
  const upcoming = useQuery({
    queryKey: [...moneyKeys.upcoming(householdId), rules.dataUpdatedAt],
    queryFn: () => recurringApi.upcoming(householdId),
    enabled: rules.isSuccess, // the rules call tops up the forecast first
  });
  const all = upcoming.data ?? [];
  // Daily things (milk, newspaper) would fill the list: show only today's and
  // late ones, and sum up the rest in one line per rule.
  const items = all.filter((i) => i.frequency !== "DAILY" || i.due_date <= today);
  const laterDaily = Object.values(
    all
      .filter((i) => i.frequency === "DAILY" && i.due_date > today)
      .reduce<Record<string, { name: string; count: number; amount: number }>>((acc, i) => {
        const row = (acc[i.rule_id] ??= { name: i.description, count: 0, amount: 0 });
        row.count += 1;
        row.amount += Number(i.expected_amount);
        return acc;
      }, {}),
  );
  const late = items.filter((i) => i.due_date < today);
  const out = all.filter((i) => i.target_type === "EXPENSE").reduce((s, i) => s + Number(i.expected_amount), 0);
  const incoming = all.filter((i) => i.target_type === "INCOME").reduce((s, i) => s + Number(i.expected_amount), 0);
  const current = open?.kind === "confirm" ? items.find((i) => i.id === open.id) : undefined;

  const groups: { title: string; rows: UpcomingItem[] }[] = [
    { title: "Late", rows: late },
    { title: "Today", rows: items.filter((i) => i.due_date === today) },
    { title: "Next 7 days", rows: items.filter((i) => i.due_date > today && i.due_date <= addDays(today, 7)) },
    { title: "Later", rows: items.filter((i) => i.due_date > addDays(today, 7)) },
  ].filter((g) => g.rows.length > 0);

  return (
    <>
      <PageHeader
        title="Repeating payments"
        description="Rent, the maid's salary, school fees, your salary: set them up once and we remind you when each one is due. Nothing is counted until you confirm it was paid."
        actions={
          can("recurring.manage") && (
            <Button onClick={() => setOpen({ kind: "rule", rule: null })}>
              <Plus aria-hidden /> New repeating payment
            </Button>
          )
        }
      />

      {rules.isPending ? (
        <ListSkeleton rows={4} />
      ) : rules.isError ? (
        <ErrorState error={rules.error} onRetry={() => rules.refetch()} />
      ) : rules.data.length === 0 ? (
        <Card>
          <EmptyState
            icon={Repeat}
            title="Nothing repeating yet"
            description="Add the things you pay or receive again and again. For example: Rent ₹25,000 every month on the 5th, or Milk ₹60 every day."
            action={
              can("recurring.manage") && (
                <Button onClick={() => setOpen({ kind: "rule", rule: null })}>
                  <Plus aria-hidden /> New repeating payment
                </Button>
              )
            }
          />
        </Card>
      ) : (
        <>
          <div className="grid-auto-fit gap-3 [--min:9.5rem] sm:gap-4 md:[--min:12rem]">
            <StatCard
              label="Waiting to confirm"
              value={upcoming.isPending ? "–" : String(items.length)}
              hint={late.length ? `${late.length} late` : "Due by now or in the next 35 days"}
              icon={AlarmClock}
              tone={late.length ? "warning" : "default"}
              loading={upcoming.isPending}
            />
            <StatCard label="Going out" value={formatINR(out, { whole: true })} hint="Expected, next 35 days" icon={ArrowUpRight} loading={upcoming.isPending} />
            <StatCard
              label="Coming in"
              value={formatINR(incoming, { whole: true })}
              hint="Expected, next 35 days"
              icon={ArrowDownLeft}
              tone="success"
              loading={upcoming.isPending}
            />
          </div>

          <Section title="Coming up" description="Confirm when it is paid (you can change the amount), or skip it this time.">
            <Card className="overflow-hidden">
              {upcoming.isPending ? (
                <ListSkeleton rows={3} />
              ) : upcoming.isError ? (
                <div className="p-4">
                  <ErrorState error={upcoming.error} onRetry={() => upcoming.refetch()} />
                </div>
              ) : groups.length === 0 ? (
                <p className="p-4 text-sm text-muted-foreground sm:p-5">Nothing due in the next 35 days.</p>
              ) : (
                groups.map((g) => (
                  <div key={g.title}>
                    <h3
                      className={cn(
                        "border-b bg-muted/50 px-4 py-2 text-xs font-semibold tracking-wide text-muted-foreground uppercase sm:px-5",
                        g.title === "Late" && "text-warning",
                      )}
                    >
                      {g.title}
                    </h3>
                    <ul className="divide-y border-b last:border-b-0">
                      {g.rows.map((i) => (
                        <UpcomingRow key={i.id} item={i} today={today} onConfirm={() => setOpen({ kind: "confirm", id: i.id })} />
                      ))}
                    </ul>
                  </div>
                ))
              )}
              {laterDaily.length > 0 && (
                <p className="border-t bg-muted/30 px-4 py-3 text-xs text-muted-foreground sm:px-5">
                  Daily items show on their day.{" "}
                  {laterDaily.map((d) => `${d.name}: ${d.count} more days, ${formatINR(d.amount, { whole: true })}`).join(" · ")}
                </p>
              )}
            </Card>
          </Section>

          <Section title="Your repeating payments">
            <Card className="overflow-hidden">
              <DataTable
                caption="Repeating payments"
                rows={rules.data}
                rowKey={(r) => r.id}
                columns={[
                  {
                    key: "name",
                    header: "Name",
                    cell: (r) => (
                      <div className="min-w-0">
                        <div className="font-medium">{r.description}</div>
                        <div className="text-xs text-muted-foreground">
                          {r.schedule_text}
                          {r.category && ` · ${r.category.name}`}
                        </div>
                      </div>
                    ),
                  },
                  {
                    key: "type",
                    header: "Type",
                    hideBelow: "md",
                    cell: (r) => (r.target_type === "INCOME" ? "Coming in" : "Going out"),
                  },
                  {
                    key: "amount",
                    header: "Amount",
                    align: "right",
                    className: "tabular-nums whitespace-nowrap",
                    cell: (r) => (
                      <>
                        {formatINR(r.amount)}
                        {r.amount_varies && <span className="block text-xs text-muted-foreground">changes</span>}
                      </>
                    ),
                  },
                  {
                    key: "next",
                    header: "Next",
                    className: "whitespace-nowrap",
                    cell: (r) => (r.status === "ACTIVE" && r.next_due ? shortDate(r.next_due) : "–"),
                  },
                  { key: "status", header: "Status", cell: (r) => <RuleStatusBadge status={r.status} /> },
                  ...(can("recurring.manage")
                    ? [{ key: "actions", header: <span className="sr-only">Actions</span>, align: "right" as const, cell: (r: RecurringRule) => <RuleMenu rule={r} onEdit={() => setOpen({ kind: "rule", rule: r })} /> }]
                    : []),
                ]}
                mobileRow={(r) => (
                  <div className="flex items-start gap-3">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                        <span className="font-medium">{r.description}</span>
                        <RuleStatusBadge status={r.status} />
                      </div>
                      <div className="text-xs text-muted-foreground">
                        {r.schedule_text}
                        {r.status === "ACTIVE" && r.next_due && ` · next ${shortDate(r.next_due)}`}
                      </div>
                    </div>
                    <span className="shrink-0 font-semibold tabular-nums">{formatINR(r.amount)}</span>
                    {can("recurring.manage") && <RuleMenu rule={r} onEdit={() => setOpen({ kind: "rule", rule: r })} />}
                  </div>
                )}
              />
            </Card>
          </Section>
        </>
      )}

      <Dialog open={open !== null} onOpenChange={(o) => !o && setOpen(null)}>
        {open?.kind === "rule" && <RuleDialog key={open.rule?.id ?? "new"} rule={open.rule} onDone={() => setOpen(null)} />}
        {open?.kind === "confirm" && current && <ConfirmItemDialog key={current.id} item={current} onDone={() => setOpen(null)} />}
      </Dialog>
    </>
  );
}

function UpcomingRow({ item, today, onConfirm }: { item: UpcomingItem; today: string; onConfirm: () => void }) {
  const { householdId, can } = useHousehold();
  const qc = useQueryClient();
  const skip = useMutation({
    mutationFn: () => recurringApi.skip(householdId, item.id),
    onSuccess: () => qc.invalidateQueries({ queryKey: moneyKeys.all(householdId) }),
  });
  const incoming = item.target_type === "INCOME";
  const canAct = can("recurring.confirm") && can(incoming ? "income.add" : "expense.add");
  const lateDays = item.due_date < today;

  return (
    <li className="flex flex-wrap items-center gap-x-4 gap-y-3 px-4 py-3.5 sm:px-5">
      <div className="flex min-w-0 flex-1 basis-56 items-center gap-3">
        <span
          className={cn(
            "flex size-10 shrink-0 items-center justify-center rounded-md",
            incoming ? "bg-success-soft text-success" : "bg-accent text-primary",
          )}
        >
          {incoming ? <ArrowDownLeft className="size-[18px]" aria-hidden /> : <ArrowUpRight className="size-[18px]" aria-hidden />}
        </span>
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-x-2">
            <span className="font-medium">{item.description}</span>
            {item.amount_varies && <Badge variant="info">Check amount</Badge>}
          </div>
          <div className={cn("text-xs text-muted-foreground", lateDays && "font-medium text-warning")}>
            {item.due_date === today ? "Due today" : `${lateDays ? "Was due" : "Due"} ${shortDate(item.due_date)}`}
            {item.category && ` · ${item.category.name}`}
          </div>
        </div>
      </div>
      <span className="font-heading font-semibold tabular-nums">
        {incoming ? "+" : ""}
        {formatINR(item.expected_amount)}
      </span>
      {canAct && (
        <div className="flex w-full gap-2 sm:w-auto">
          <Button size="sm" className="flex-1 sm:flex-none" onClick={onConfirm}>
            <Check aria-hidden /> {incoming ? "Received" : "Paid"}
          </Button>
          <Button size="sm" variant="outline" className="flex-1 sm:flex-none" disabled={skip.isPending} onClick={() => skip.mutate()}>
            <X aria-hidden /> Skip
          </Button>
        </div>
      )}
      {skip.isError && (
        <div className="w-full">
          <InlineError error={skip.error} />
        </div>
      )}
    </li>
  );
}

function RuleMenu({ rule, onEdit }: { rule: RecurringRule; onEdit: () => void }) {
  const { householdId } = useHousehold();
  const qc = useQueryClient();
  const [ending, setEnding] = useState(false);
  const act = useMutation({
    mutationFn: (action: "pause" | "resume" | "end") => recurringApi.action(householdId, rule.id, action),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: moneyKeys.all(householdId) });
      setEnding(false);
    },
  });
  if (rule.status === "ENDED") return <span className="inline-block size-9" aria-hidden />;
  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="ghost" size="icon-sm" aria-label={`Options for ${rule.description}`}>
            <MoreHorizontal aria-hidden />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          <DropdownMenuItem onSelect={onEdit}>
            <Pencil aria-hidden /> Change
          </DropdownMenuItem>
          {rule.status === "ACTIVE" ? (
            <DropdownMenuItem onSelect={() => act.mutate("pause")}>
              <Pause aria-hidden /> Pause
            </DropdownMenuItem>
          ) : (
            <DropdownMenuItem onSelect={() => act.mutate("resume")}>
              <Play aria-hidden /> Resume
            </DropdownMenuItem>
          )}
          <DropdownMenuItem onSelect={() => setEnding(true)}>
            <Ban aria-hidden /> Stop for good
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      <Dialog open={ending} onOpenChange={setEnding}>
        <DialogContent size="sm">
          <DialogHeader>
            <DialogTitle>Stop &ldquo;{rule.description}&rdquo;?</DialogTitle>
            <DialogDescription>No more reminders will come. Entries you already confirmed stay as they are.</DialogDescription>
          </DialogHeader>
          <DialogBody>
            <InlineError error={act.error} />
          </DialogBody>
          <DialogFooter>
            <Button variant="outline" onClick={() => setEnding(false)}>
              Keep it
            </Button>
            <Button variant="destructive" disabled={act.isPending} onClick={() => act.mutate("end")}>
              {act.isPending ? "Stopping…" : "Stop it"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
