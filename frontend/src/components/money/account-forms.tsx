"use client";

/**
 * Money accounts: add / edit an account, and move money between two of them
 * (ATM withdrawal, paying the credit card bill, moving savings).
 */
import { useQuery } from "@tanstack/react-query";
import { Banknote, CircleEllipsis, CreditCard, Landmark, Smartphone, type LucideIcon } from "lucide-react";
import { useState } from "react";

import { InlineError } from "@/components/error-text";
import { FormField, FormGrid } from "@/components/form-field";
import { fieldErrorOf, generalError, useProjectMutation } from "@/components/money/project-forms";
import { Button } from "@/components/ui/button";
import {
  DialogBody,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import {
  accountApi,
  householdApi,
  type MoneyAccount,
  type MoneyAccountInput,
  type MoneyAccountKind,
} from "@/lib/api";
import { keys, useHousehold } from "@/lib/household";
import { formatINR, moneyKeys } from "@/lib/money";
import { cn } from "@/lib/utils";

export const ACCOUNT_KINDS: { value: MoneyAccountKind; label: string; hint: string }[] = [
  { value: "BANK", label: "Bank account", hint: "Savings or current account" },
  { value: "CASH", label: "Cash", hint: "Cash at home or in your wallet" },
  { value: "WALLET", label: "UPI / wallet", hint: "Paytm, PhonePe, Amazon Pay balance" },
  { value: "CREDIT_CARD", label: "Credit card", hint: "Spending adds to what you owe" },
  { value: "OTHER", label: "Other", hint: "Anything else that holds money" },
];

const ICONS: Record<MoneyAccountKind, LucideIcon> = {
  BANK: Landmark,
  CASH: Banknote,
  WALLET: Smartphone,
  CREDIT_CARD: CreditCard,
  OTHER: CircleEllipsis,
};

export function AccountIcon({ kind, className }: { kind: MoneyAccountKind; className?: string }) {
  const Icon = ICONS[kind] ?? CircleEllipsis;
  return (
    <span
      className={cn(
        "flex size-10 shrink-0 items-center justify-center rounded-md",
        kind === "CREDIT_CARD" ? "bg-warning-soft text-warning" : "bg-accent text-primary",
        className,
      )}
      aria-hidden
    >
      <Icon className="size-5" />
    </span>
  );
}

/** "₹12,500" for a bank, "₹4,000 due" for a card. */
export function accountAmount(a: Pick<MoneyAccount, "kind" | "balance" | "due">) {
  if (a.kind === "CREDIT_CARD") return { value: formatINR(a.due), label: "due", negative: Number(a.due) > 0 };
  return { value: formatINR(a.balance), label: "balance", negative: Number(a.balance) < 0 };
}

export function useAccounts(includeArchived = false) {
  const { householdId, can } = useHousehold();
  return useQuery({
    queryKey: moneyKeys.accounts(householdId, includeArchived),
    queryFn: () => accountApi.list(householdId, includeArchived),
    enabled: can("account.view"),
  });
}

const money = (v: string) => v.replace(/[^\d.]/g, "");
const signedMoney = (v: string) => v.replace(/[^\d.-]/g, "").replace(/(?!^)-/g, "");

export function AccountDialog({
  account,
  today,
  onDone,
}: {
  account?: MoneyAccount;
  today: string;
  onDone: (a?: MoneyAccount) => void;
}) {
  const { householdId } = useHousehold();
  const people = useQuery({ queryKey: keys.people(householdId), queryFn: () => householdApi.people(householdId) }).data ?? [];
  const [f, setF] = useState({
    name: account?.name ?? "",
    kind: account?.kind ?? ("BANK" as MoneyAccountKind),
    institution: account?.institution ?? "",
    last4: account?.last4 ?? "",
    holder_id: account?.holder_id ?? "",
    opening_balance: account ? String(Number(account.opening_balance)) : "",
    opening_date: account?.opening_date ?? today,
    credit_limit: account?.credit_limit ? String(Number(account.credit_limit)) : "",
    include_in_total: account?.include_in_total ?? true,
    notes: account?.notes ?? "",
  });
  const set = (patch: Partial<typeof f>) => setF({ ...f, ...patch });
  const card = f.kind === "CREDIT_CARD";
  const save = useProjectMutation((): Promise<MoneyAccount> => {
    const body: MoneyAccountInput = {
      ...f,
      holder_id: f.holder_id || null,
      opening_balance: f.opening_balance || "0",
      credit_limit: card && f.credit_limit ? f.credit_limit : null,
    };
    return account
      ? accountApi.update(householdId, account.id, { ...body, version: account.version })
      : accountApi.create(householdId, body);
  }, onDone);
  const err = fieldErrorOf(save.error);
  return (
    <DialogContent>
      <form className="flex min-h-0 flex-1 flex-col" onSubmit={(e) => { e.preventDefault(); save.mutate(undefined); }}>
        <DialogHeader>
          <DialogTitle>{account ? `Edit ${account.name}` : "Add an account"}</DialogTitle>
          <DialogDescription>
            Where your money sits. Pick it when you add income or an expense, and its balance stays up to date.
          </DialogDescription>
        </DialogHeader>
        <DialogBody className="flex flex-col gap-4">
          <FormGrid>
            <FormField id="ac-kind" label="Type" error={err("kind")} hint={ACCOUNT_KINDS.find((k) => k.value === f.kind)?.hint}>
              <NativeSelect id="ac-kind" value={f.kind} onChange={(e) => set({ kind: e.target.value as MoneyAccountKind })}>
                {ACCOUNT_KINDS.map((k) => (
                  <option key={k.value} value={k.value}>
                    {k.label}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField id="ac-name" label="Name" error={err("name")}>
              <Input
                id="ac-name"
                required
                maxLength={80}
                placeholder={card ? "HDFC Millennia card" : f.kind === "CASH" ? "Cash at home" : "SBI Savings"}
                value={f.name}
                onChange={(e) => set({ name: e.target.value })}
              />
            </FormField>
            {f.kind !== "CASH" && (
              <FormField id="ac-inst" label={card ? "Card issuer" : "Bank or app"} optional error={err("institution")}>
                <Input id="ac-inst" maxLength={80} placeholder={f.kind === "WALLET" ? "Paytm" : "SBI"} value={f.institution} onChange={(e) => set({ institution: e.target.value })} />
              </FormField>
            )}
            {f.kind !== "CASH" && (
              <FormField id="ac-last4" label="Last 4 digits" optional error={err("last4")} hint="Never the full number.">
                <Input
                  id="ac-last4"
                  inputMode="numeric"
                  maxLength={4}
                  autoComplete="off"
                  value={f.last4}
                  onChange={(e) => set({ last4: e.target.value.replace(/\D/g, "").slice(0, 4) })}
                />
              </FormField>
            )}
            <FormField
              id="ac-open"
              label={card ? "Amount owed on the start date (₹)" : "Balance on the start date (₹)"}
              optional
              error={err("opening_balance")}
              hint={card ? "What the card statement showed." : "Check your bank app or passbook."}
            >
              <Input
                id="ac-open"
                inputMode="decimal"
                placeholder="0"
                value={f.opening_balance}
                onChange={(e) => set({ opening_balance: card ? money(e.target.value) : signedMoney(e.target.value) })}
              />
            </FormField>
            <FormField id="ac-date" label="Start date" error={err("opening_date")} hint="Entries before this date don't change the balance.">
              <Input id="ac-date" type="date" required max={today} value={f.opening_date} onChange={(e) => set({ opening_date: e.target.value })} />
            </FormField>
            {card && (
              <FormField id="ac-limit" label="Credit limit (₹)" optional error={err("credit_limit")}>
                <Input id="ac-limit" inputMode="decimal" value={f.credit_limit} onChange={(e) => set({ credit_limit: money(e.target.value) })} />
              </FormField>
            )}
            <FormField id="ac-holder" label="Whose account" optional error={err("holder_id")}>
              <NativeSelect id="ac-holder" value={f.holder_id} onChange={(e) => set({ holder_id: e.target.value })}>
                <option value="">Family / joint</option>
                {people.filter((p) => p.is_active || p.id === f.holder_id).map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField id="ac-notes" label="Note" optional className="col-span-full" error={err("notes")}>
              <Input id="ac-notes" maxLength={300} placeholder="Salary account, Koramangala branch" value={f.notes} onChange={(e) => set({ notes: e.target.value })} />
            </FormField>
          </FormGrid>
          <label htmlFor="ac-total" className="flex items-start justify-between gap-4 rounded-lg border px-4 py-3">
            <span>
              <span className="block text-sm font-medium">Count in family totals</span>
              <span className="block text-xs text-muted-foreground">Turn off for money you look after for someone else.</span>
            </span>
            <Switch id="ac-total" checked={f.include_in_total} onCheckedChange={(v) => set({ include_in_total: v })} />
          </label>
          <InlineError error={generalError(save.error)} />
        </DialogBody>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={() => onDone()}>
            Cancel
          </Button>
          <Button type="submit" disabled={save.isPending}>
            {save.isPending ? "Saving…" : account ? "Save changes" : "Add account"}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  );
}

/** Move money between two of your own accounts. Not income, not spending. */
export function MoveMoneyDialog({
  accounts,
  today,
  fromId,
  toId,
  onDone,
}: {
  accounts: MoneyAccount[];
  today: string;
  fromId?: string;
  toId?: string;
  onDone: () => void;
}) {
  const { householdId } = useHousehold();
  const active = accounts.filter((a) => !a.is_archived);
  const [f, setF] = useState({
    from_account_id: fromId ?? active.find((a) => a.kind === "BANK")?.id ?? active[0]?.id ?? "",
    to_account_id: toId ?? "",
    amount: "",
    transfer_date: today,
    note: "",
    reference_no: "",
  });
  const set = (patch: Partial<typeof f>) => setF({ ...f, ...patch });
  const move = useProjectMutation(() => accountApi.transfer(householdId, f), onDone);
  const err = fieldErrorOf(move.error);
  const to = active.find((a) => a.id === f.to_account_id);
  const from = active.find((a) => a.id === f.from_account_id);
  const example =
    to?.kind === "CREDIT_CARD"
      ? "Paying the card bill lowers what you owe."
      : to?.kind === "CASH" && from?.kind === "BANK"
        ? "Like an ATM withdrawal."
        : "Moving your own money is not income or spending, so totals don't change.";
  return (
    <DialogContent>
      <form className="flex min-h-0 flex-1 flex-col" onSubmit={(e) => { e.preventDefault(); move.mutate(undefined); }}>
        <DialogHeader>
          <DialogTitle>Move money</DialogTitle>
          <DialogDescription>{example}</DialogDescription>
        </DialogHeader>
        <DialogBody className="flex flex-col gap-4">
          <FormGrid>
            <FormField id="mv-from" label="From" error={err("from_account_id")}>
              <NativeSelect id="mv-from" required value={f.from_account_id} onChange={(e) => set({ from_account_id: e.target.value })}>
                {active.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField id="mv-to" label="To" error={err("to_account_id")}>
              <NativeSelect id="mv-to" required value={f.to_account_id} onChange={(e) => set({ to_account_id: e.target.value })}>
                <option value="" disabled>
                  Choose an account
                </option>
                {active
                  .filter((a) => a.id !== f.from_account_id)
                  .map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.name}
                    </option>
                  ))}
              </NativeSelect>
            </FormField>
            <FormField id="mv-amount" label="Amount (₹)" error={err("amount")}>
              <Input id="mv-amount" required inputMode="decimal" value={f.amount} onChange={(e) => set({ amount: money(e.target.value) })} />
            </FormField>
            <FormField id="mv-date" label="Date" error={err("transfer_date")}>
              <Input id="mv-date" type="date" required max={today} value={f.transfer_date} onChange={(e) => set({ transfer_date: e.target.value })} />
            </FormField>
            <FormField id="mv-note" label="Note" optional>
              <Input id="mv-note" maxLength={200} placeholder="ATM withdrawal" value={f.note} onChange={(e) => set({ note: e.target.value })} />
            </FormField>
            <FormField id="mv-ref" label="UPI / UTR reference" optional>
              <Input id="mv-ref" maxLength={64} autoComplete="off" value={f.reference_no} onChange={(e) => set({ reference_no: e.target.value })} />
            </FormField>
          </FormGrid>
          <InlineError error={generalError(move.error)} />
        </DialogBody>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onDone}>
            Cancel
          </Button>
          <Button type="submit" disabled={move.isPending || !f.to_account_id}>
            {move.isPending ? "Saving…" : "Move money"}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  );
}
