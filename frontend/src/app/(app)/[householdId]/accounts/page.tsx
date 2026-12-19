"use client";

/** Money accounts: how much is in each bank, cash and wallet, and what each card owes. */
import { useQuery } from "@tanstack/react-query";
import { ArrowLeftRight, ChevronRight, CreditCard, Landmark, Plus, Scale, Wallet } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { PageHeader, Section } from "@/components/layout/page-header";
import { AccountDialog, AccountIcon, MoveMoneyDialog, accountAmount, useAccounts } from "@/components/money/account-forms";
import { StatCard } from "@/components/stat-card";
import { EmptyState, ErrorState, ListSkeleton } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { accountApi, type MoneyAccount } from "@/lib/api";
import { useHousehold } from "@/lib/household";
import { formatINR, moneyKeys, todayISO } from "@/lib/money";
import { cn } from "@/lib/utils";

export default function AccountsPage() {
  const { householdId, household, can } = useHousehold();
  const today = todayISO(household?.timezone);
  const base = `/${householdId}`;
  const [dialog, setDialog] = useState<"add" | "move" | null>(null);
  const [showArchived, setShowArchived] = useState(false);
  const accounts = useAccounts(true);
  const summary = useQuery({
    queryKey: moneyKeys.accountsSummary(householdId),
    queryFn: () => accountApi.summary(householdId),
    enabled: can("account.view"),
  });
  const manage = can("account.manage");
  const all = accounts.data ?? [];
  const active = all.filter((a) => !a.is_archived);
  const archived = all.filter((a) => a.is_archived);
  const s = summary.data;

  const actions = manage && (
    <>
      {active.length >= 2 && (
        <Button variant="outline" onClick={() => setDialog("move")}>
          <ArrowLeftRight aria-hidden /> Move money
        </Button>
      )}
      <Button onClick={() => setDialog("add")}>
        <Plus aria-hidden /> Add account
      </Button>
    </>
  );

  if (!can("account.view")) {
    // Accounts is an optional module; when it is switched off nobody holds account.view.
    return (
      <>
        <PageHeader title="Accounts" />
        <Card>
          <EmptyState
            icon={Landmark}
            title="Accounts is switched off"
            description="This app is set up without bank, cash and card balances. Your income, expenses, budgets and reports work as usual."
          />
        </Card>
      </>
    );
  }

  return (
    <>
      <PageHeader
        title="Accounts"
        description="Your bank accounts, cash, UPI wallets and credit cards. Pick an account when you add income or an expense, and its balance keeps itself up to date."
        actions={actions}
      />

      {active.length > 0 && (
        <div className="grid-auto-fit gap-3 [--min:9.5rem] sm:gap-4 md:[--min:12rem]">
          <StatCard label="Money you have" value={s ? formatINR(s.money_you_have, { whole: true }) : "–"} loading={summary.isPending} hint="Banks, cash and wallets" icon={Wallet} tone="success" />
          <StatCard label="Card dues" value={s ? formatINR(s.card_dues, { whole: true }) : "–"} loading={summary.isPending} hint="What you owe on credit cards" icon={CreditCard} tone="warning" />
          <StatCard label="After paying cards" value={s ? formatINR(s.net, { whole: true }) : "–"} loading={summary.isPending} hint="Money you have − card dues" icon={Scale} tone="info" />
        </div>
      )}

      {accounts.isPending ? (
        <Card>
          <ListSkeleton />
        </Card>
      ) : accounts.isError ? (
        <Card className="p-4 sm:p-5">
          <ErrorState error={accounts.error} onRetry={() => accounts.refetch()} />
        </Card>
      ) : active.length === 0 && archived.length === 0 ? (
        <Card>
          <EmptyState
            icon={Landmark}
            title="No accounts yet"
            description="Add your bank account, the cash at home and any credit card. Start with today's balance: older entries don't need to be re-entered."
            action={
              manage && (
                <Button onClick={() => setDialog("add")}>
                  <Plus aria-hidden /> Add your first account
                </Button>
              )
            }
          />
        </Card>
      ) : (
        <>
          {active.length > 0 ? <AccountList accounts={active} base={base} /> : <p className="text-sm text-muted-foreground">All accounts are archived.</p>}
          {archived.length > 0 && (
            <Section
              title="Archived"
              actions={
                <Button variant="ghost" size="sm" onClick={() => setShowArchived(!showArchived)} aria-expanded={showArchived}>
                  {showArchived ? "Hide" : `Show ${archived.length}`}
                </Button>
              }
            >
              {showArchived && <AccountList accounts={archived} base={base} />}
            </Section>
          )}
        </>
      )}

      <Dialog open={dialog !== null} onOpenChange={(o) => !o && setDialog(null)}>
        {dialog === "add" && <AccountDialog today={today} onDone={() => setDialog(null)} />}
        {dialog === "move" && <MoveMoneyDialog accounts={active} today={today} onDone={() => setDialog(null)} />}
      </Dialog>
    </>
  );
}

function AccountList({ accounts, base }: { accounts: MoneyAccount[]; base: string }) {
  return (
    <Card className="overflow-hidden">
      <ul className="divide-y">
        {accounts.map((a) => {
          const amt = accountAmount(a);
          return (
            <li key={a.id}>
              <Link
                href={`${base}/accounts/${a.id}`}
                className="flex items-center gap-3 px-4 py-4 transition-colors hover:bg-muted/50 focus-visible:bg-muted/50 focus-visible:outline-none sm:gap-4 sm:px-5"
              >
                <AccountIcon kind={a.kind} />
                <span className="min-w-0 flex-1">
                  <span className="flex flex-wrap items-center gap-2">
                    <span className="truncate font-semibold">{a.name}</span>
                    {!a.include_in_total && <Badge variant="muted">Not in totals</Badge>}
                    {a.is_archived && <Badge variant="muted">Archived</Badge>}
                  </span>
                  <span className="block truncate text-xs text-muted-foreground">
                    {[a.kind_label, a.institution, a.masked_number, a.holder_name].filter(Boolean).join(" · ")}
                  </span>
                </span>
                <span className="text-right">
                  <span className={cn("block font-heading text-lg font-semibold tabular-nums", amt.negative && "text-destructive")}>{amt.value}</span>
                  <span className="block text-xs text-muted-foreground">
                    {a.kind === "CREDIT_CARD" && a.available_credit ? `${formatINR(a.available_credit, { whole: true })} available` : amt.label}
                  </span>
                </span>
                <ChevronRight className="size-4 shrink-0 text-muted-foreground" aria-hidden />
              </Link>
            </li>
          );
        })}
      </ul>
    </Card>
  );
}
