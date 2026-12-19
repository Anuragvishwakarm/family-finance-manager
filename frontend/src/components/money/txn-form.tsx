"use client";

/**
 * Add or edit one income or expense entry.
 *
 * Opens in Quick mode (amount, category, date, how it was paid) so a daily
 * expense takes seconds on a phone. "More details" shows the rest. Before a
 * new expense is saved we ask the server whether it looks like a duplicate.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, ChevronDown, ChevronUp } from "lucide-react";
import { useState } from "react";

import { InlineError } from "@/components/error-text";
import { FormField, FormGrid } from "@/components/form-field";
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
import { useAccounts } from "@/components/money/account-forms";
import { ApiError, householdApi, moneyApi, type LedgerKind, type Txn, type TxnInput } from "@/lib/api";
import { keys, useHousehold } from "@/lib/household";
import { categoryTree, formatINR, moneyKeys, newIdempotencyKey, shortDate, todayISO } from "@/lib/money";
import { cn } from "@/lib/utils";

const LAST_METHOD = (hid: string) => `ffm.lastMethod.${hid}`;
const LAST_ACCOUNT = (hid: string) => `ffm.lastAccount.${hid}`;

export function TxnFormDialog({ kind, txn, onDone }: { kind: LedgerKind; txn: Txn | null; onDone: () => void }) {
  const { householdId, household } = useHousehold();
  const queryClient = useQueryClient();
  const isExpense = kind === "expenses";
  const apiKind = isExpense ? "EXPENSE" : "INCOME";

  const categories = useQuery({
    queryKey: [...moneyKeys.categories(householdId), apiKind],
    queryFn: () => moneyApi.categories(householdId, { kind: apiKind }),
  });
  const methods = useQuery({ queryKey: moneyKeys.methods(householdId), queryFn: () => moneyApi.paymentMethods(householdId) });
  const people = useQuery({ queryKey: keys.people(householdId), queryFn: () => householdApi.people(householdId) });
  const accounts = useAccounts(true);

  const [form, setForm] = useState(() => ({
    amount: txn ? String(Number(txn.amount)) : "",
    category_id: txn?.category?.id ?? "",
    subcategory_id: txn?.subcategory?.id ?? "",
    txn_date: txn?.txn_date ?? todayISO(household?.timezone),
    payment_method_id:
      txn?.payment_method?.id ??
      (typeof window !== "undefined" ? (localStorage.getItem(LAST_METHOD(householdId)) ?? "") : ""),
    account_id: txn
      ? (txn.account?.id ?? "")
      : typeof window !== "undefined"
        ? (localStorage.getItem(LAST_ACCOUNT(householdId)) ?? "")
        : "",
    paid_by_person_id: txn?.paid_by_person?.id ?? "",
    description: txn?.description ?? "",
    nature: (txn?.nature ?? "") as "" | "REGULAR" | "EXTRA",
    scope: txn?.scope ?? "FAMILY",
    reference_no: txn?.reference_no ?? "",
  }));
  const [details, setDetails] = useState(Boolean(txn));
  const [duplicates, setDuplicates] = useState<Txn[] | null>(null);
  const [idempotencyKey] = useState(newIdempotencyKey);
  const set = (patch: Partial<typeof form>) => {
    setDuplicates(null);
    setForm((f) => ({ ...f, ...patch }));
  };

  const tree = categoryTree(categories.data ?? []);
  const parent = tree.find((c) => c.id === form.category_id);
  // Keep showing an archived category on an old entry so editing it does not blank it.
  const keepOld = txn?.category && !parent ? txn.category : null;
  const methodList = (methods.data ?? []).filter((m) => m.is_active || m.id === form.payment_method_id);
  const accountList = (accounts.data ?? []).filter((a) => !a.is_archived || a.id === form.account_id);
  // A remembered account that was archived or deleted since is quietly dropped.
  const accountId = accountList.some((a) => a.id === form.account_id) ? form.account_id : "";

  const body = (): TxnInput => ({
    txn_date: form.txn_date,
    amount: form.amount,
    category_id: form.category_id,
    subcategory_id: form.subcategory_id || null,
    payment_method_id: form.payment_method_id || null,
    // Only when accounts are switched on (the list loads): otherwise a stored link is left alone.
    ...(accountList.length > 0 && { account_id: accountId || null }),
    paid_by_person_id: form.paid_by_person_id || null,
    description: form.description,
    reference_no: form.reference_no,
    entry_mode: details ? "DETAILED" : "QUICK",
    ...(isExpense && { scope: form.scope, ...(form.nature && { nature: form.nature }) }),
    ...(txn && { version: txn.version }),
  });

  const save = useMutation({
    mutationFn: async (force: boolean) => {
      if (isExpense && !txn && !force) {
        const check = await moneyApi.checkDuplicate(householdId, {
          amount: form.amount,
          category_id: form.category_id,
          txn_date: form.txn_date,
          reference_no: form.reference_no,
        });
        if (check.duplicates.length) {
          setDuplicates(check.duplicates);
          return null;
        }
      }
      return txn
        ? moneyApi.update(householdId, kind, txn.id, body())
        : moneyApi.create(householdId, kind, body(), idempotencyKey);
    },
    onSuccess: (saved) => {
      if (!saved) return;
      if (form.payment_method_id) localStorage.setItem(LAST_METHOD(householdId), form.payment_method_id);
      if (!txn) localStorage.setItem(LAST_ACCOUNT(householdId), accountId);
      queryClient.invalidateQueries({ queryKey: moneyKeys.all(householdId) });
      onDone();
    },
  });
  const fieldError = (name: string) =>
    save.error instanceof ApiError ? save.error.fields[name]?.[0] : undefined;
  const otherError = save.error instanceof ApiError && Object.keys(save.error.fields).length ? null : save.error;

  const noun = isExpense ? "expense" : "income";
  return (
    <DialogContent>
      <form
        className="flex min-h-0 flex-1 flex-col"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate(false);
        }}
      >
        <DialogHeader>
          <DialogTitle>{txn ? `Edit ${noun}` : isExpense ? "Add expense" : "Add income"}</DialogTitle>
          <DialogDescription>
            {isExpense ? "Amount, category and how you paid is enough." : "Money that came in, like salary or rent received."}
          </DialogDescription>
        </DialogHeader>
        <DialogBody className="flex flex-col gap-4">
          <FormGrid>
            <FormField id="txn-amount" label="Amount (₹)" error={fieldError("amount")}>
              <Input
                id="txn-amount"
                inputMode="decimal"
                autoComplete="off"
                required
                autoFocus={!txn}
                placeholder="0"
                className="font-heading text-lg font-semibold tabular-nums"
                value={form.amount}
                onChange={(e) => set({ amount: e.target.value.replace(/[^\d.]/g, "") })}
                aria-invalid={Boolean(fieldError("amount"))}
              />
            </FormField>
            <FormField id="txn-category" label="Category" error={fieldError("category_id")}>
              <NativeSelect
                id="txn-category"
                required
                value={form.category_id}
                onChange={(e) => set({ category_id: e.target.value, subcategory_id: "" })}
              >
                <option value="" disabled>
                  {categories.isPending ? "Loading…" : "Choose a category"}
                </option>
                {keepOld && <option value={keepOld.id}>{keepOld.name} (archived)</option>}
                {tree.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField id="txn-date" label="Date" error={fieldError("txn_date")}>
              <Input
                id="txn-date"
                type="date"
                required
                value={form.txn_date}
                onChange={(e) => set({ txn_date: e.target.value })}
              />
            </FormField>
            <FormField id="txn-method" label={isExpense ? "Paid with" : "Received in"} optional error={fieldError("payment_method_id")}>
              <NativeSelect
                id="txn-method"
                value={form.payment_method_id}
                onChange={(e) => set({ payment_method_id: e.target.value })}
              >
                <option value="">Not set</option>
                {methodList.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.label}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            {accountList.length > 0 && (
              <FormField
                id="txn-account"
                label={isExpense ? "From account" : "Into account"}
                optional
                error={fieldError("account_id")}
                hint="Keeps that account's balance up to date."
              >
                <NativeSelect id="txn-account" value={accountId} onChange={(e) => set({ account_id: e.target.value })}>
                  <option value="">No account</option>
                  {accountList.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.name}
                      {a.is_archived ? " (archived)" : ""}
                    </option>
                  ))}
                </NativeSelect>
              </FormField>
            )}
          </FormGrid>

          <button
            type="button"
            className="flex min-h-11 items-center gap-1.5 self-start rounded-md text-sm font-semibold text-primary hover:underline focus-visible:ring-[3px] focus-visible:ring-ring/40 focus-visible:outline-none"
            aria-expanded={details}
            onClick={() => setDetails((v) => !v)}
          >
            {details ? <ChevronUp className="size-4" aria-hidden /> : <ChevronDown className="size-4" aria-hidden />}
            {details ? "Fewer details" : "More details"}
          </button>

          {details && (
            <FormGrid>
              {parent && parent.children.length > 0 && (
                <FormField id="txn-sub" label="Subcategory" optional error={fieldError("subcategory_id")}>
                  <NativeSelect id="txn-sub" value={form.subcategory_id} onChange={(e) => set({ subcategory_id: e.target.value })}>
                    <option value="">None</option>
                    {parent.children.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                  </NativeSelect>
                </FormField>
              )}
              <FormField id="txn-person" label={isExpense ? "Paid by" : "Received by"} optional error={fieldError("paid_by_person_id")}>
                <NativeSelect id="txn-person" value={form.paid_by_person_id} onChange={(e) => set({ paid_by_person_id: e.target.value })}>
                  <option value="">Not set</option>
                  {(people.data ?? [])
                    .filter((p) => p.is_active || p.id === form.paid_by_person_id)
                    .map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name}
                      </option>
                    ))}
                </NativeSelect>
              </FormField>
              {isExpense && (
                <>
                  <FormField
                    id="txn-nature"
                    label="Regular or extra"
                    hint={parent ? `${parent.name} is usually ${parent.default_nature === "REGULAR" ? "regular" : "extra"}.` : undefined}
                  >
                    <NativeSelect
                      id="txn-nature"
                      value={form.nature}
                      onChange={(e) => set({ nature: e.target.value as typeof form.nature })}
                    >
                      <option value="">{txn ? "Keep as is" : "Use the category's usual"}</option>
                      <option value="REGULAR">Regular (monthly needs)</option>
                      <option value="EXTRA">Extra (one-off, treats)</option>
                    </NativeSelect>
                  </FormField>
                  <FormField
                    id="txn-scope"
                    label="Who can see it"
                    hint={form.scope === "PERSONAL" ? "Only you and Admins (unless your household shares personal entries)." : undefined}
                  >
                    <NativeSelect
                      id="txn-scope"
                      value={form.scope}
                      onChange={(e) => set({ scope: e.target.value as "FAMILY" | "PERSONAL" })}
                    >
                      <option value="FAMILY">Family expense</option>
                      <option value="PERSONAL">Personal expense</option>
                    </NativeSelect>
                  </FormField>
                </>
              )}
              <FormField id="txn-ref" label="UPI / UTR / cheque no." optional error={fieldError("reference_no")}>
                <Input id="txn-ref" autoComplete="off" value={form.reference_no} onChange={(e) => set({ reference_no: e.target.value })} />
              </FormField>
              <FormField id="txn-desc" label="Note" optional className="col-span-full" error={fieldError("description")}>
                <Input
                  id="txn-desc"
                  placeholder={isExpense ? "Diwali sweets from Haldiram's" : "December salary"}
                  value={form.description}
                  onChange={(e) => set({ description: e.target.value })}
                />
              </FormField>
            </FormGrid>
          )}

          {duplicates && (
            <div role="alert" className="flex flex-col gap-2 rounded-md border border-warning/30 bg-warning-soft p-3 text-sm">
              <div className="flex items-center gap-2 font-semibold text-warning">
                <AlertTriangle className="size-4" aria-hidden /> This looks like an entry you already added
              </div>
              <ul className="flex flex-col gap-1">
                {duplicates.map((d) => (
                  <li key={d.id} className="flex flex-wrap justify-between gap-2">
                    <span>
                      {d.category?.name} · {shortDate(d.txn_date)}
                      {d.reference_no && ` · ${d.reference_no}`}
                    </span>
                    <span className="font-semibold tabular-nums">{formatINR(d.amount)}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
          <InlineError error={otherError} />
        </DialogBody>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onDone}>
            Cancel
          </Button>
          {duplicates ? (
            <Button type="button" disabled={save.isPending} onClick={() => save.mutate(true)}>
              {save.isPending ? "Saving…" : "Save anyway"}
            </Button>
          ) : (
            <Button type="submit" disabled={save.isPending} className={cn(save.isPending && "cursor-wait")}>
              {save.isPending ? "Saving…" : "Save"}
            </Button>
          )}
        </DialogFooter>
      </form>
    </DialogContent>
  );
}
