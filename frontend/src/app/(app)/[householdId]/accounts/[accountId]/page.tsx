"use client";

/** One account: its balance and a statement with a running balance, like a passbook. */
import { useQuery } from "@tanstack/react-query";
import { Archive, ArchiveRestore, ArrowDownLeft, ArrowLeftRight, ArrowUpRight, Pencil, Trash2, Undo2, Wallet } from "lucide-react";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";

import { ConfirmDialog } from "@/components/confirm-dialog";
import { DataTable } from "@/components/data-table";
import { FormField } from "@/components/form-field";
import { PageHeader, Section } from "@/components/layout/page-header";
import { AccountDialog, AccountIcon, MoveMoneyDialog, accountAmount, useAccounts } from "@/components/money/account-forms";
import { useProjectMutation } from "@/components/money/project-forms";
import { StatCard } from "@/components/stat-card";
import { EmptyState, ErrorState, ListSkeleton } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { accountApi, type MoneyAccount, type StatementItem } from "@/lib/api";
import { useHousehold } from "@/lib/household";
import { FLOW_LABELS, formatINR, moneyKeys, shortDate, todayISO } from "@/lib/money";
import { cn } from "@/lib/utils";

function daysBefore(iso: string, days: number) {
  const d = new Date(`${iso}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() - days);
  return d.toISOString().slice(0, 10);
}

export default function AccountPage() {
  const { accountId } = useParams<{ accountId: string }>();
  const { householdId, household, can } = useHousehold();
  const router = useRouter();
  const today = todayISO(household?.timezone);
  const [range, setRange] = useState({ from: daysBefore(today, 89), to: today });
  const [dialog, setDialog] = useState<"edit" | "move" | null>(null);
  const accounts = useAccounts(true);
  const st = useQuery({
    queryKey: moneyKeys.statement(householdId, accountId, range.from, range.to),
    queryFn: () => accountApi.statement(householdId, accountId, range.from, range.to),
  });
  const archive = useProjectMutation((on: boolean) =>
    accountApi.update(householdId, accountId, { is_archived: on, version: st.data?.account.version }),
  );
  const remove = useProjectMutation(
    () => accountApi.remove(householdId, accountId),
    () => router.push(`/${householdId}/accounts`),
  );
  const manage = can("account.manage");

  if (st.isPending) return <ListSkeleton />;
  if (st.isError) return <ErrorState error={st.error} onRetry={() => st.refetch()} />;
  const s = st.data;
  const a = s.account;
  const card = a.kind === "CREDIT_CARD";
  const amt = accountAmount(a);
  // For cards, show movements as the change to what you owe.
  const shown = (v: string) => (card ? -Number(v) : Number(v));

  return (
    <>
      <PageHeader
        back={{ href: `/${householdId}/accounts`, label: "Accounts" }}
        title={
          <span className="flex items-center gap-3">
            <AccountIcon kind={a.kind} />
            <span className="min-w-0">{a.name}</span>
          </span>
        }
        meta={
          <span className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
            {[a.kind_label, a.institution, a.masked_number, a.holder_name].filter(Boolean).join(" · ")}
            {a.is_archived && <Badge variant="muted">Archived</Badge>}
            {!a.include_in_total && <Badge variant="muted">Not in totals</Badge>}
          </span>
        }
        actions={
          manage && (
            <>
              {!a.is_archived && (accounts.data ?? []).filter((x) => !x.is_archived).length >= 2 && (
                <Button onClick={() => setDialog("move")}>
                  <ArrowLeftRight aria-hidden /> {card ? "Pay card bill" : "Move money"}
                </Button>
              )}
              <Button variant="outline" onClick={() => setDialog("edit")}>
                <Pencil aria-hidden /> Edit
              </Button>
              <ConfirmDialog
                trigger={
                  <Button variant="outline">
                    {a.is_archived ? <ArchiveRestore aria-hidden /> : <Archive aria-hidden />} {a.is_archived ? "Restore" : "Archive"}
                  </Button>
                }
                title={a.is_archived ? `Restore ${a.name}?` : `Archive ${a.name}?`}
                description={
                  a.is_archived
                    ? "It shows in lists and totals again."
                    : "It disappears from lists and totals, but its history stays. You can restore it any time."
                }
                confirmLabel={a.is_archived ? "Restore" : "Archive"}
                destructive={false}
                isPending={archive.isPending}
                error={archive.error}
                onConfirm={() => archive.mutate(!a.is_archived)}
              />
              {s.items.length === 0 && (
                <ConfirmDialog
                  trigger={
                    <Button variant="ghost" aria-label={`Delete ${a.name}`}>
                      <Trash2 aria-hidden />
                    </Button>
                  }
                  title={`Delete ${a.name}?`}
                  description="Only possible while nothing has been recorded on it. Otherwise archive it."
                  confirmLabel="Delete account"
                  isPending={remove.isPending}
                  error={remove.error}
                  onConfirm={() => remove.mutate(undefined)}
                />
              )}
            </>
          )
        }
      />

      <div className="grid-auto-fit gap-3 [--min:9.5rem] sm:gap-4 md:[--min:12rem]">
        <StatCard
          label={card ? "Owed today" : "Balance today"}
          value={<span className={cn(amt.negative && "text-destructive")}>{amt.value}</span>}
          hint={card && a.available_credit ? `${formatINR(a.available_credit, { whole: true })} of ${formatINR(a.credit_limit, { whole: true })} available` : `Started ${shortDate(a.opening_date)}`}
          icon={Wallet}
        />
        <StatCard
          label={card ? "Spent on card" : "Money in"}
          value={formatINR(card ? s.money_out : s.money_in, { whole: true })}
          hint={`${shortDate(s.from)} – ${shortDate(s.to)}`}
          icon={card ? ArrowUpRight : ArrowDownLeft}
          tone={card ? "warning" : "success"}
        />
        <StatCard
          label={card ? "Paid off" : "Money out"}
          value={formatINR(card ? s.money_in : s.money_out, { whole: true })}
          hint={`${shortDate(s.from)} – ${shortDate(s.to)}`}
          icon={card ? ArrowDownLeft : ArrowUpRight}
          tone={card ? "success" : "warning"}
        />
      </div>

      <Section
        title="Statement"
        description={`${card ? "Owed" : "Balance"} on ${shortDate(s.from)}: ${formatINR(shown(s.opening))} · on ${shortDate(s.to)}: ${formatINR(shown(s.closing))}`}
      >
        <div className="flex flex-wrap items-end gap-3">
          <FormField id="st-from" label="From">
            <Input id="st-from" type="date" min={a.opening_date} max={range.to} value={s.from} onChange={(e) => e.target.value && setRange({ ...range, from: e.target.value })} />
          </FormField>
          <FormField id="st-to" label="To">
            <Input id="st-to" type="date" min={s.from} max={today} value={s.to} onChange={(e) => e.target.value && setRange({ ...range, to: e.target.value })} />
          </FormField>
        </div>
        <Card className="overflow-hidden">
          {s.items.length === 0 ? (
            <EmptyState
              icon={Wallet}
              title="Nothing in these dates"
              description="When you add income or an expense, choose this account under “Account”. Moves between accounts show here too."
            />
          ) : (
            <DataTable
              caption={`Statement for ${a.name}`}
              rows={s.items}
              rowKey={(i) => `${i.kind}-${i.id}`}
              columns={[
                { key: "date", header: "Date", cell: (i) => <span className="whitespace-nowrap">{shortDate(i.date)}</span> },
                { key: "what", header: "Details", cell: (i) => <Details item={i} /> },
                {
                  key: "amt",
                  header: card ? "Change in dues" : "Amount",
                  align: "right",
                  cell: (i) => <Amount value={shown(i.amount)} card={card} />,
                },
                {
                  key: "bal",
                  header: card ? "Owed after" : "Balance",
                  align: "right",
                  cell: (i) => <span className="tabular-nums text-muted-foreground">{formatINR(shown(i.balance_after))}</span>,
                },
                {
                  key: "undo",
                  header: <span className="sr-only">Actions</span>,
                  align: "right",
                  cell: (i) => (i.kind === "transfer" && manage ? <UndoTransfer item={i} /> : null),
                },
              ]}
              mobileRow={(i) => (
                <div className="flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <Details item={i} />
                    <div className="text-xs text-muted-foreground">{shortDate(i.date)}</div>
                  </div>
                  <div className="flex items-center gap-1 text-right">
                    <div>
                      <Amount value={shown(i.amount)} card={card} />
                      <div className="text-xs text-muted-foreground tabular-nums">{formatINR(shown(i.balance_after))}</div>
                    </div>
                    {i.kind === "transfer" && manage && <UndoTransfer item={i} />}
                  </div>
                </div>
              )}
            />
          )}
        </Card>
      </Section>

      <Dialog open={dialog !== null} onOpenChange={(o) => !o && setDialog(null)}>
        {dialog === "edit" && <AccountDialog account={a} today={today} onDone={() => setDialog(null)} />}
        {dialog === "move" && (
          <MoveMoneyDialog
            accounts={(accounts.data ?? []) as MoneyAccount[]}
            today={today}
            fromId={card ? undefined : a.id}
            toId={card ? a.id : undefined}
            onDone={() => setDialog(null)}
          />
        )}
      </Dialog>
    </>
  );
}

function Details({ item }: { item: StatementItem }) {
  const label = item.kind === "transfer" ? "Moved between accounts" : (item.category ?? FLOW_LABELS[item.flow_class] ?? item.flow_class);
  return (
    <span className="block min-w-0">
      <span className="block truncate font-medium">{item.description || label}</span>
      {item.description && item.description !== label && <span className="block truncate text-xs text-muted-foreground">{label}</span>}
    </span>
  );
}

function Amount({ value, card }: { value: number; card: boolean }) {
  // Bank: + is good. Card: + means you owe more.
  const good = card ? value < 0 : value > 0;
  return (
    <span className={cn("font-semibold tabular-nums whitespace-nowrap", good ? "text-success" : "text-foreground")}>
      {value > 0 ? "+" : value < 0 ? "−" : ""}
      {formatINR(Math.abs(value))}
    </span>
  );
}

function UndoTransfer({ item }: { item: StatementItem }) {
  const { householdId } = useHousehold();
  const undo = useProjectMutation(() => accountApi.voidTransfer(householdId, item.id));
  return (
    <ConfirmDialog
      trigger={
        <Button size="sm" variant="ghost" aria-label={`Undo move of ${formatINR(Math.abs(Number(item.amount)))}`}>
          <Undo2 aria-hidden />
        </Button>
      }
      title="Undo this move?"
      description={`${formatINR(Math.abs(Number(item.amount)))} on ${shortDate(item.date)}. Both accounts go back to how they were.`}
      confirmLabel="Undo move"
      isPending={undo.isPending}
      error={undo.error}
      onConfirm={() => undo.mutate(undefined)}
    />
  );
}
