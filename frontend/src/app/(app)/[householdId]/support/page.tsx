"use client";

/**
 * Family support (design W10–W12): money received from and sent to family in
 * other cities. It is cash flow, never income or an expense.
 */
import { useQuery } from "@tanstack/react-query";
import { ArrowDownLeft, ArrowUpRight, ChevronLeft, ChevronRight, Clock3, HandCoins, Plus, Repeat2, Users } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";

import { DataTable } from "@/components/data-table";
import { PageHeader, Section } from "@/components/layout/page-header";
import { Segmented } from "@/components/money/segmented";
import {
  DIRECTIONS,
  DirectionIcon,
  PeopleDialog,
  TransferDetailDialog,
  TransferDialog,
  TransferStatusBadge,
  useContributors,
} from "@/components/money/support-forms";
import { StatCard } from "@/components/stat-card";
import { EmptyState, ErrorState, ListSkeleton } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { supportApi, type SupportPersonTotal, type Transfer } from "@/lib/api";
import { useHousehold } from "@/lib/household";
import { formatINR, monthLabel, monthRange, moneyKeys, shiftMonth, shortDate, todayISO } from "@/lib/money";

type Filter = "all" | "INBOUND" | "OUTBOUND" | "INTERNAL";
type Open = { kind: "new" } | { kind: "people" } | { kind: "transfer"; id: string } | null;

export default function SupportPage() {
  return (
    <Suspense fallback={<ListSkeleton />}>
      <Support />
    </Suspense>
  );
}

function Support() {
  const { householdId, household, can } = useHousehold();
  const params = useSearchParams();
  const today = todayISO(household?.timezone);
  const [month, setMonth] = useState(`${today.slice(0, 7)}-01`);
  const [filter, setFilter] = useState<Filter>("all");
  const linked = params.get("transfer");
  const [open, setOpen] = useState<Open>(linked ? { kind: "transfer", id: linked } : null);
  const { from, to } = monthRange(month);
  const summary = useQuery({ queryKey: moneyKeys.supportSummary(householdId, from, to), queryFn: () => supportApi.summary(householdId, from, to) });
  const waiting = useQuery({
    queryKey: moneyKeys.transfers(householdId, { status: "open" }),
    queryFn: () => supportApi.transfers(householdId, { status: "open" }),
  });
  const filters = { from, to, ...(filter !== "all" && { direction: filter }) };
  const transfers = useQuery({ queryKey: moneyKeys.transfers(householdId, filters), queryFn: () => supportApi.transfers(householdId, filters) });
  const people = useContributors();
  const s = summary.data;
  const isThisMonth = month.slice(0, 7) === today.slice(0, 7);
  const noPeople = people.data && people.data.length === 0;

  const transferById = (id: string) =>
    [...(transfers.data ?? []), ...(waiting.data ?? [])].find((t) => t.id === id);
  const opened = open?.kind === "transfer" ? transferById(open.id) : undefined;
  const single = useQuery({
    queryKey: [...moneyKeys.transfers(householdId, {}), "one", open?.kind === "transfer" ? open.id : ""],
    queryFn: () => supportApi.transfer(householdId, (open as { id: string }).id),
    enabled: open?.kind === "transfer" && !opened && !transfers.isPending && !waiting.isPending,
  });
  const current = opened ?? single.data;

  return (
    <>
      <PageHeader
        title="Family support"
        description="Money from your children or sent to parents in another city. It is not income or an expense: it shows in cash flow and in what you save."
        actions={
          <>
            {can("support.add") && (
              <Button onClick={() => setOpen({ kind: "new" })}>
                <Plus aria-hidden /> Record money
              </Button>
            )}
            <Button variant="outline" onClick={() => setOpen({ kind: "people" })}>
              <Users aria-hidden /> People
            </Button>
          </>
        }
      />

      <div className="flex flex-wrap items-center gap-2">
        <Button variant="outline" size="icon-sm" aria-label="Previous month" onClick={() => setMonth(shiftMonth(month, -1))}>
          <ChevronLeft aria-hidden />
        </Button>
        <h2 className="min-w-36 text-center font-heading text-lg font-semibold" aria-live="polite">
          {monthLabel(month)}
        </h2>
        <Button variant="outline" size="icon-sm" aria-label="Next month" disabled={isThisMonth} onClick={() => setMonth(shiftMonth(month, 1))}>
          <ChevronRight aria-hidden />
        </Button>
        {!isThisMonth && (
          <Button variant="ghost" size="sm" onClick={() => setMonth(`${today.slice(0, 7)}-01`)}>
            This month
          </Button>
        )}
      </div>

      <div className="grid-auto-fit gap-3 [--min:9.5rem] sm:gap-4 md:[--min:12rem]">
        <StatCard label="Received" value={formatINR(s?.received, { whole: true })} hint="Arrived in the account" icon={ArrowDownLeft} loading={summary.isPending} tone="success" />
        <StatCard label="Sent" value={formatINR(s?.sent, { whole: true })} hint="Left the account" icon={ArrowUpRight} loading={summary.isPending} tone="warning" />
        <StatCard
          label="On its way"
          value={formatINR(s?.pending_inbound, { whole: true })}
          hint={s ? (s.pending_count ? `${s.pending_count} to confirm` : "Nothing waiting") : undefined}
          icon={Clock3}
          loading={summary.isPending}
          tone="info"
        />
        <StatCard label="Within family here" value={formatINR(s?.internal, { whole: true })} hint="Not counted anywhere" icon={Repeat2} loading={summary.isPending} />
      </div>

      {noPeople ? (
        <Card>
          <EmptyState
            icon={HandCoins}
            title="Who sends or receives family money?"
            description="Add the people first, for example your son in Bengaluru and your mother in Varanasi, and yourselves. Then record each transfer."
            action={
              can("support.add") && (
                <Button onClick={() => setOpen({ kind: "people" })}>
                  <Users aria-hidden /> Add people
                </Button>
              )
            }
          />
        </Card>
      ) : (
        <>
          {(waiting.data?.length ?? 0) > 0 && (
            <Section title="Waiting" description="Money on its way to you, and money you plan to send.">
              <Card className="overflow-hidden">
                <TransferRows rows={waiting.data!} onOpen={(id) => setOpen({ kind: "transfer", id })} />
              </Card>
            </Section>
          )}

          <div className="grid min-w-0 gap-(--section-gap) xl:grid-cols-[minmax(0,3fr)_minmax(18rem,2fr)]">
            <Section
              title={`Transfers in ${monthLabel(month, "short")}`}
              description="By the date the money moved."
              actions={
                <Segmented
                  label="Show"
                  value={filter}
                  onChange={setFilter}
                  options={[
                    { value: "all", label: "All" },
                    { value: "INBOUND", label: "Received" },
                    { value: "OUTBOUND", label: "Sent" },
                    { value: "INTERNAL", label: "Within" },
                  ]}
                />
              }
            >
              <Card className="overflow-hidden">
                {transfers.isPending ? (
                  <ListSkeleton rows={3} />
                ) : transfers.isError ? (
                  <div className="p-4">
                    <ErrorState error={transfers.error} onRetry={() => transfers.refetch()} />
                  </div>
                ) : transfers.data.length === 0 ? (
                  <p className="p-4 text-sm text-muted-foreground sm:p-5">Nothing recorded for this month.</p>
                ) : (
                  <TransferRows rows={transfers.data} onOpen={(id) => setOpen({ kind: "transfer", id })} />
                )}
              </Card>
            </Section>

            <div className="flex min-w-0 flex-col gap-(--section-gap)">
              <PeopleCard title={`From family, for ${monthLabel(month, "short")}`} rows={s?.by_sender} empty="Nothing received for this month." />
              <PeopleCard title={`To family, for ${monthLabel(month, "short")}`} rows={s?.by_receiver} empty="Nothing sent for this month." />
            </div>
          </div>

          {s && <MonthTable months={s.months} />}
        </>
      )}

      <Dialog open={open !== null} onOpenChange={(o) => !o && setOpen(null)}>
        {open?.kind === "new" && <TransferDialog today={today} onDone={() => setOpen(null)} />}
        {open?.kind === "people" && <PeopleDialog onDone={() => setOpen(null)} />}
        {open?.kind === "transfer" && current && <TransferDetailDialog key={`${current.id}-${current.version}`} transfer={current} today={today} onDone={() => setOpen(null)} />}
      </Dialog>
    </>
  );
}

function TransferRows({ rows, onOpen }: { rows: Transfer[]; onOpen: (id: string) => void }) {
  const who = (t: Transfer) => (t.direction === "INBOUND" ? `From ${t.sender.name}` : `${t.sender.name} → ${t.receiver.name}`);
  const sign = (t: Transfer) => (t.direction === "INBOUND" ? "+" : t.direction === "OUTBOUND" ? "−" : "");
  const amount = (t: Transfer) => (
    <span className={t.status === "CANCELLED" ? "line-through text-subtle-foreground tabular-nums" : "font-semibold tabular-nums"}>
      {sign(t)}
      {formatINR(t.amount)}
    </span>
  );
  return (
    <DataTable
      caption="Family money transfers"
      rows={rows}
      rowKey={(t) => t.id}
      columns={[
        {
          key: "who",
          header: "Who",
          cell: (t) => (
            <button type="button" onClick={() => onOpen(t.id)} className="flex min-w-0 items-center gap-3 text-left hover:underline focus-visible:underline focus-visible:outline-none">
              <DirectionIcon direction={t.direction} />
              <span className="min-w-0">
                <span className="block truncate font-medium">{who(t)}</span>
                <span className="block truncate text-xs text-muted-foreground">
                  {DIRECTIONS[t.direction].short} · {t.purpose_label}
                </span>
              </span>
            </button>
          ),
        },
        { key: "date", header: "Date", cell: (t) => <span className="whitespace-nowrap">{shortDate(t.transfer_date)}</span> },
        { key: "for", header: "For", hideBelow: "lg", cell: (t) => <span className="whitespace-nowrap text-muted-foreground">{monthLabel(t.applicable_month, "short")}</span> },
        { key: "status", header: "Status", hideBelow: "md", cell: (t) => <TransferStatusBadge t={t} /> },
        { key: "amount", header: "Amount", align: "right", cell: amount },
      ]}
      mobileRow={(t) => (
        <button type="button" onClick={() => onOpen(t.id)} className="flex w-full items-center gap-3 text-left">
          <DirectionIcon direction={t.direction} />
          <span className="min-w-0 flex-1">
            <span className="block truncate font-medium">{who(t)}</span>
            <span className="flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
              {shortDate(t.transfer_date)} <TransferStatusBadge t={t} />
            </span>
          </span>
          {amount(t)}
        </button>
      )}
    />
  );
}

function PeopleCard({ title, rows, empty }: { title: string; rows?: SupportPersonTotal[]; empty: string }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">{title}</CardTitle>
      </CardHeader>
      <CardContent className="text-sm">
        {!rows ? (
          <ListSkeleton rows={2} />
        ) : rows.length === 0 ? (
          <p className="text-muted-foreground">{empty}</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {rows.map((r) => (
              <li key={r.id} className="flex items-baseline justify-between gap-3">
                <span className="min-w-0 truncate">
                  {r.name} <span className="text-xs text-muted-foreground">{[r.relationship, r.city].filter(Boolean).join(", ")}</span>
                </span>
                <span className="font-semibold tabular-nums">{formatINR(r.amount, { whole: true })}</span>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

/** Last 12 months by the month the money was meant for. Two series, labelled; bars share one scale. */
function MonthTable({ months }: { months: { month: string; received: string; sent: string }[] }) {
  // Skip the empty months before the first transfer.
  const first = months.findIndex((m) => Number(m.received) > 0 || Number(m.sent) > 0);
  const rows = months.slice(Math.max(first, 0)).reverse();
  const max = Math.max(1, ...months.flatMap((m) => [Number(m.received), Number(m.sent)]));
  if (months.every((m) => Number(m.received) === 0 && Number(m.sent) === 0)) return null;
  const bar = (value: string, colour: string) => (
    <span className="flex items-center gap-2">
      <span className="hidden h-2 flex-1 overflow-hidden rounded-full bg-muted sm:block" aria-hidden>
        <span className="block h-full rounded-full" style={{ width: `${(Number(value) / max) * 100}%`, background: colour }} />
      </span>
      <span className="w-24 text-right tabular-nums">{formatINR(value, { whole: true })}</span>
    </span>
  );
  return (
    <Section title={rows.length < 12 ? `Last ${rows.length} months` : "Last 12 months"} description="By the month the money was for, so money sent on 31 March for April counts in April.">
      <Card className="overflow-hidden">
        <DataTable
          caption="Family money by month"
          rows={rows}
          rowKey={(m) => m.month}
          columns={[
            { key: "m", header: "Month", cell: (m) => <span className="whitespace-nowrap font-medium">{monthLabel(m.month, "short")}</span> },
            { key: "r", header: "Received", cell: (m) => bar(m.received, "#00b894") },
            { key: "s", header: "Sent", cell: (m) => bar(m.sent, "#f47230") },
          ]}
          mobileRow={(m) => (
            <div className="flex items-center justify-between gap-3">
              <span className="font-medium">{monthLabel(m.month, "short")}</span>
              <span className="text-right text-xs tabular-nums">
                <span className="block">Received {formatINR(m.received, { whole: true })}</span>
                <span className="block text-muted-foreground">Sent {formatINR(m.sent, { whole: true })}</span>
              </span>
            </div>
          )}
        />
      </Card>
    </Section>
  );
}
