"use client";

/**
 * Bills: this month's bills (due, overdue, paid), paying them, and the bill
 * accounts they come from. Paying a bill records the expense automatically.
 */
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CalendarClock, CheckCircle2, ChevronLeft, ChevronRight, Pencil, Plus, ReceiptText } from "lucide-react";
import { useState } from "react";

import { ConfirmDialog } from "@/components/confirm-dialog";
import { DataTable } from "@/components/data-table";
import { InlineError } from "@/components/error-text";
import { FormField, FormGrid } from "@/components/form-field";
import { PageHeader, Section } from "@/components/layout/page-header";
import { EmptyState, ErrorState, ListSkeleton } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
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
import { NativeSelect } from "@/components/ui/select";
import { ApiError, billApi, moneyApi, type Bill, type BillAccount } from "@/lib/api";
import { useHousehold } from "@/lib/household";
import {
  categoryIcon,
  categoryTree,
  formatINR,
  monthLabel,
  monthRange,
  moneyKeys,
  shiftMonth,
  shortDate,
  todayISO,
} from "@/lib/money";
import { cn } from "@/lib/utils";

const TABS = [
  { value: "due", label: "Due" },
  { value: "overdue", label: "Overdue" },
  { value: "paid", label: "Paid" },
  { value: "all", label: "All" },
] as const;

export function BillStatusBadge({ bill }: { bill: Bill }) {
  switch (bill.display_status) {
    case "OVERDUE":
      return (
        <Badge variant="danger">
          <AlertTriangle className="size-3" aria-hidden /> Overdue
        </Badge>
      );
    case "PAID":
      return (
        <Badge variant="success">
          <CheckCircle2 className="size-3" aria-hidden /> Paid
        </Badge>
      );
    case "PARTIALLY_PAID":
      return <Badge variant="warning">Part paid</Badge>;
    case "CANCELLED":
      return <Badge variant="muted">Cancelled</Badge>;
    default:
      return (
        <Badge variant="info">
          <CalendarClock className="size-3" aria-hidden /> Due
        </Badge>
      );
  }
}

export default function BillsPage() {
  const { householdId, household, can } = useHousehold();
  const thisMonth = monthRange(todayISO(household?.timezone)).from;
  const [month, setMonth] = useState(thisMonth);
  const [tab, setTab] = useState<(typeof TABS)[number]["value"]>("all");
  const [paying, setPaying] = useState<Bill | null>(null);
  const [viewing, setViewing] = useState<Bill | null>(null);
  const [editingAccount, setEditingAccount] = useState<BillAccount | "new" | null>(null);
  const [addingBill, setAddingBill] = useState(false);

  const bills = useQuery({
    queryKey: moneyKeys.bills(householdId, month, tab),
    queryFn: () => billApi.list(householdId, month, tab),
    placeholderData: keepPreviousData,
  });
  const accounts = useQuery({ queryKey: moneyKeys.billAccounts(householdId), queryFn: () => billApi.accounts(householdId) });
  const manage = can("bill.manage");
  const canPay = can("bill.pay");
  const isOpen = (b: Bill) => b.status === "UNPAID" || b.status === "PARTIALLY_PAID";

  const provider = (b: Bill) => {
    const Icon = categoryIcon(b.account.icon);
    return (
      <span className="flex min-w-0 items-center gap-3">
        <span className="flex size-9 shrink-0 items-center justify-center rounded-md bg-muted" aria-hidden>
          <Icon className="size-[18px]" style={{ color: b.account.colour || undefined }} />
        </span>
        <span className="min-w-0">
          <span className="block truncate font-semibold">{b.account.provider_name}</span>
          <span className="block truncate text-xs text-muted-foreground">
            {b.account.category}
            {b.account.consumer_number_masked && ` · ${b.account.consumer_number_masked}`}
          </span>
        </span>
      </span>
    );
  };
  const amount = (b: Bill) => (
    <span className="flex flex-col items-end">
      <span className="font-semibold whitespace-nowrap tabular-nums">{formatINR(b.amount)}</span>
      {b.status === "PARTIALLY_PAID" && (
        <span className="text-xs text-muted-foreground tabular-nums">{formatINR(b.remaining)} left</span>
      )}
      {b.is_estimate && isOpen(b) && <span className="text-xs text-muted-foreground">usual amount</span>}
    </span>
  );
  const actions = (b: Bill) => (
    <span className="flex justify-end gap-1">
      {canPay && isOpen(b) && (
        <Button size="sm" onClick={() => setPaying(b)}>
          Pay
        </Button>
      )}
      <Button size="sm" variant="outline" onClick={() => setViewing(b)} aria-label={`Details of ${b.account.provider_name} bill`}>
        Details
      </Button>
    </span>
  );

  return (
    <>
      <PageHeader
        title="Bills"
        description="Electricity, Wi-Fi, mobile, maintenance and more. Paying a bill here records the expense for you."
        actions={
          manage && (
            <>
              {accounts.data && accounts.data.length > 0 && (
                <Button variant="outline" onClick={() => setAddingBill(true)}>
                  <Plus aria-hidden /> Add a bill
                </Button>
              )}
              <Button onClick={() => setEditingAccount("new")}>
                <Plus aria-hidden /> New bill account
              </Button>
            </>
          )
        }
      />

      <Card className="flex flex-wrap items-center gap-2 p-3 sm:p-4">
        <div className="flex items-center gap-1" role="group" aria-label="Month">
          <Button size="icon-sm" variant="outline" aria-label="Previous month" onClick={() => setMonth(shiftMonth(month, -1))}>
            <ChevronLeft aria-hidden />
          </Button>
          <span className="min-w-36 text-center font-heading text-sm font-semibold" aria-live="polite">
            {monthLabel(month)}
          </span>
          <Button size="icon-sm" variant="outline" aria-label="Next month" onClick={() => setMonth(shiftMonth(month, 1))}>
            <ChevronRight aria-hidden />
          </Button>
        </div>
        <div className="inline-flex flex-wrap rounded-md border bg-card p-1" role="tablist" aria-label="Show">
          {TABS.map((t) => (
            <button
              key={t.value}
              role="tab"
              aria-selected={tab === t.value}
              onClick={() => setTab(t.value)}
              className={cn(
                "min-h-9 rounded px-3 text-sm font-semibold transition-colors focus-visible:ring-[3px] focus-visible:ring-ring/40 focus-visible:outline-none",
                tab === t.value ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground",
              )}
            >
              {t.label}
            </button>
          ))}
        </div>
        {tab === "overdue" && <span className="text-xs text-muted-foreground">Overdue bills from every month</span>}
      </Card>

      <Card className="overflow-hidden">
        {bills.isPending ? (
          <ListSkeleton />
        ) : bills.isError ? (
          <div className="p-4 sm:p-5">
            <ErrorState error={bills.error} onRetry={() => bills.refetch()} />
          </div>
        ) : bills.data.length === 0 ? (
          <EmptyState
            icon={ReceiptText}
            title={accounts.data?.length ? "No bills here" : "No bill accounts yet"}
            description={
              accounts.data?.length
                ? "Nothing matches this month and filter."
                : "Add a bill account like \"Electricity, BSES, due on the 10th\". Each month's bill then appears here by itself."
            }
            action={
              manage &&
              !accounts.data?.length && (
                <Button onClick={() => setEditingAccount("new")}>
                  <Plus aria-hidden /> New bill account
                </Button>
              )
            }
          />
        ) : (
          <DataTable
            caption={`Bills, ${monthLabel(month)}`}
            rows={bills.data}
            rowKey={(b) => b.id}
            columns={[
              { key: "provider", header: "Bill", cell: provider },
              { key: "due", header: "Due", cell: (b) => <span className="whitespace-nowrap">{shortDate(b.due_date)}</span> },
              { key: "status", header: "Status", cell: (b) => <BillStatusBadge bill={b} /> },
              { key: "amount", header: "Amount", align: "right", cell: amount },
              { key: "actions", header: <span className="sr-only">Actions</span>, align: "right", cell: actions },
            ]}
            mobileRow={(b) => (
              <div className="flex flex-col gap-2">
                <div className="flex items-start justify-between gap-3">
                  {provider(b)}
                  {amount(b)}
                </div>
                <div className="flex flex-wrap items-center justify-between gap-2 pl-12">
                  <span className="flex items-center gap-2 text-xs text-muted-foreground">
                    <BillStatusBadge bill={b} /> due {shortDate(b.due_date)}
                  </span>
                  {actions(b)}
                </div>
              </div>
            )}
          />
        )}
      </Card>

      <Section title="Bill accounts" description="The bills you pay regularly. Turn one off when you stop paying it.">
        <Card className="overflow-hidden">
          {accounts.isPending ? (
            <ListSkeleton rows={2} />
          ) : !accounts.data?.length ? (
            <p className="p-5 text-sm text-muted-foreground">None yet.</p>
          ) : (
            <ul className="divide-y">
              {accounts.data.map((a) => {
                const Icon = categoryIcon(a.category.icon);
                return (
                  <li key={a.id} className={cn("flex items-center gap-3 px-4 py-3 sm:px-5", !a.is_active && "opacity-60")}>
                    <span className="flex size-9 shrink-0 items-center justify-center rounded-md bg-muted" aria-hidden>
                      <Icon className="size-[18px]" style={{ color: a.category.colour || undefined }} />
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="truncate font-semibold">{a.provider_name}</span>
                        {!a.is_active && <Badge variant="muted">Off</Badge>}
                      </div>
                      <div className="truncate text-xs text-muted-foreground">
                        Due on the {ordinal(a.due_day)} · {a.usual_amount ? `usually ${formatINR(a.usual_amount)}` : "amount varies"} ·{" "}
                        {a.category.name}
                      </div>
                    </div>
                    {manage && (
                      <Button size="sm" variant="ghost" aria-label={`Edit ${a.provider_name}`} onClick={() => setEditingAccount(a)}>
                        <Pencil aria-hidden />
                      </Button>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </Card>
      </Section>

      <Dialog open={paying !== null} onOpenChange={(o) => !o && setPaying(null)}>
        {paying && <PayDialog key={paying.id} bill={paying} onDone={() => setPaying(null)} />}
      </Dialog>
      <Dialog open={viewing !== null} onOpenChange={(o) => !o && setViewing(null)}>
        {viewing && (
          <BillDetail
            key={viewing.id}
            billId={viewing.id}
            initial={viewing}
            onPay={(b) => {
              setViewing(null);
              setPaying(b);
            }}
            onClose={() => setViewing(null)}
          />
        )}
      </Dialog>
      <Dialog open={editingAccount !== null} onOpenChange={(o) => !o && setEditingAccount(null)}>
        {editingAccount && (
          <AccountForm
            key={editingAccount === "new" ? "new" : editingAccount.id}
            account={editingAccount === "new" ? null : editingAccount}
            onDone={() => setEditingAccount(null)}
          />
        )}
      </Dialog>
      <Dialog open={addingBill} onOpenChange={setAddingBill}>
        {addingBill && <AddBillDialog month={month} accounts={accounts.data ?? []} onDone={() => setAddingBill(false)} />}
      </Dialog>
    </>
  );
}

function ordinal(n: number) {
  const s = ["th", "st", "nd", "rd"];
  const v = n % 100;
  return n + (s[(v - 20) % 10] || s[v] || s[0]);
}

function useRefresh() {
  const { householdId } = useHousehold();
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: moneyKeys.all(householdId) });
}

function PayDialog({ bill, onDone }: { bill: Bill; onDone: () => void }) {
  const { householdId, household } = useHousehold();
  const refresh = useRefresh();
  const methods = useQuery({ queryKey: moneyKeys.methods(householdId), queryFn: () => moneyApi.paymentMethods(householdId) });
  const [form, setForm] = useState({
    payment_date: todayISO(household?.timezone),
    amount: String(Number(bill.remaining)),
    payment_method_id: bill.account.payment_method_id ?? "",
    reference_no: "",
    includes_late_fee: false,
  });
  const save = useMutation({
    mutationFn: () => billApi.pay(householdId, bill.id, { ...form, payment_method_id: form.payment_method_id || null }),
    onSuccess: () => {
      refresh();
      onDone();
    },
  });
  const overpay = Number(form.amount) > Number(bill.remaining);
  const fieldError = (n: string) => (save.error instanceof ApiError ? save.error.fields[n]?.[0] : undefined);
  return (
    <DialogContent>
      <form
        className="flex min-h-0 flex-1 flex-col"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate();
        }}
      >
        <DialogHeader>
          <DialogTitle>Pay {bill.account.provider_name}</DialogTitle>
          <DialogDescription>
            {monthLabel(bill.billing_month)} bill of {formatINR(bill.amount)}
            {Number(bill.amount_paid) > 0 && `, ${formatINR(bill.amount_paid)} already paid`}. This also records the expense.
          </DialogDescription>
        </DialogHeader>
        <DialogBody className="flex flex-col gap-4">
          <FormGrid>
            <FormField id="pay-amount" label="Amount paid (₹)" error={fieldError("amount")}>
              <Input
                id="pay-amount"
                inputMode="decimal"
                required
                className="font-heading text-lg font-semibold tabular-nums"
                value={form.amount}
                onChange={(e) => setForm({ ...form, amount: e.target.value.replace(/[^\d.]/g, "") })}
              />
            </FormField>
            <FormField id="pay-date" label="Paid on" error={fieldError("payment_date")}>
              <Input id="pay-date" type="date" required value={form.payment_date} onChange={(e) => setForm({ ...form, payment_date: e.target.value })} />
            </FormField>
            <FormField id="pay-method" label="Paid with" optional>
              <NativeSelect id="pay-method" value={form.payment_method_id} onChange={(e) => setForm({ ...form, payment_method_id: e.target.value })}>
                <option value="">Not set</option>
                {(methods.data ?? []).map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.label}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField id="pay-ref" label="UPI / UTR / receipt no." optional>
              <Input id="pay-ref" autoComplete="off" value={form.reference_no} onChange={(e) => setForm({ ...form, reference_no: e.target.value })} />
            </FormField>
          </FormGrid>
          {overpay && (
            <Checkbox
              id="pay-late-fee"
              checked={form.includes_late_fee}
              onChange={(e) => setForm({ ...form, includes_late_fee: e.target.checked })}
              label={`This is more than the ${formatINR(bill.remaining)} due because it includes a late fee`}
            />
          )}
          <InlineError error={save.error instanceof ApiError && Object.keys(save.error.fields).length ? null : save.error} />
        </DialogBody>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onDone}>
            Cancel
          </Button>
          <Button type="submit" disabled={save.isPending}>
            {save.isPending ? "Saving…" : "Mark as paid"}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  );
}

function BillDetail({
  billId,
  initial,
  onPay,
  onClose,
}: {
  billId: string;
  initial: Bill;
  onPay: (b: Bill) => void;
  onClose: () => void;
}) {
  const { householdId, can } = useHousehold();
  const refresh = useRefresh();
  const [bill, setBill] = useState(initial);
  const [amount, setAmount] = useState(String(Number(initial.amount)));
  const after = (b: Bill) => {
    setBill(b);
    setAmount(String(Number(b.amount)));
    refresh();
  };
  const update = useMutation({
    mutationFn: () => billApi.update(householdId, billId, { amount, version: bill.version }),
    onSuccess: after,
  });
  const voidPayment = useMutation({ mutationFn: (pid: string) => billApi.voidPayment(householdId, billId, pid), onSuccess: after });
  const cancel = useMutation({ mutationFn: () => billApi.cancel(householdId, billId), onSuccess: after });
  const open = bill.status === "UNPAID" || bill.status === "PARTIALLY_PAID";

  return (
    <DialogContent>
      <DialogHeader>
        <DialogTitle>{bill.account.provider_name}</DialogTitle>
        <DialogDescription>
          {monthLabel(bill.billing_month)} · due {shortDate(bill.due_date)}
        </DialogDescription>
      </DialogHeader>
      <DialogBody className="flex flex-col gap-5">
        <dl className="grid grid-cols-3 gap-3 text-sm">
          <div>
            <dt className="text-muted-foreground">Bill</dt>
            <dd className="font-semibold tabular-nums">{formatINR(bill.amount)}</dd>
          </div>
          <div>
            <dt className="text-muted-foreground">Paid</dt>
            <dd className="font-semibold tabular-nums">{formatINR(bill.amount_paid)}</dd>
          </div>
          <div>
            <dt className="text-muted-foreground">Status</dt>
            <dd>
              <BillStatusBadge bill={bill} />
            </dd>
          </div>
        </dl>

        {can("bill.manage") && open && (
          <form
            className="flex items-end gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              update.mutate();
            }}
          >
            <FormField
              id="bill-amount"
              label="Actual bill amount (₹)"
              className="flex-1"
              hint={bill.is_estimate ? "This is the usual amount. Change it when the real bill arrives." : undefined}
            >
              <Input id="bill-amount" inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value.replace(/[^\d.]/g, ""))} />
            </FormField>
            <Button type="submit" variant="outline" disabled={update.isPending || Number(amount) === Number(bill.amount)}>
              Update
            </Button>
          </form>
        )}
        <InlineError error={update.error ?? voidPayment.error ?? cancel.error} />

        <section className="flex flex-col gap-2">
          <h3 className="text-sm font-semibold">Payments</h3>
          {bill.payments.length === 0 ? (
            <p className="text-sm text-muted-foreground">No payments yet.</p>
          ) : (
            <ul className="divide-y rounded-md border">
              {bill.payments.map((p) => (
                <li key={p.id} className="flex items-center gap-3 px-3 py-2.5 text-sm">
                  <div className="min-w-0 flex-1">
                    <div className={cn("font-semibold tabular-nums", p.is_void && "text-muted-foreground line-through")}>{formatINR(p.amount)}</div>
                    <div className="truncate text-xs text-muted-foreground">
                      {shortDate(p.payment_date)}
                      {p.payment_method && ` · ${p.payment_method}`}
                      {p.reference_no && ` · ${p.reference_no}`}
                      {p.paid_by && ` · ${p.paid_by}`}
                    </div>
                  </div>
                  {p.is_void ? (
                    <Badge variant="danger">Voided</Badge>
                  ) : (
                    can("bill.pay") && (
                      <ConfirmDialog
                        trigger={
                          <Button size="sm" variant="ghost">
                            Void
                          </Button>
                        }
                        title="Void this payment?"
                        description={`${formatINR(p.amount)} on ${shortDate(p.payment_date)}. The bill goes back to unpaid for this amount, and its expense entry is voided too. This cannot be undone.`}
                        confirmLabel="Void payment"
                        isPending={voidPayment.isPending}
                        onConfirm={() => voidPayment.mutate(p.id)}
                      />
                    )
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>
      </DialogBody>
      <DialogFooter>
        {can("bill.manage") && bill.status === "UNPAID" && Number(bill.amount_paid) === 0 && (
          <ConfirmDialog
            trigger={
              <Button variant="ghost" className="text-destructive sm:mr-auto">
                Cancel this bill
              </Button>
            }
            title="Cancel this month's bill?"
            description="Use this when there is no bill this month (for example the connection was paused). It cannot be undone."
            confirmLabel="Cancel bill"
            isPending={cancel.isPending}
            onConfirm={() => cancel.mutate()}
          />
        )}
        <Button variant="outline" onClick={onClose}>
          Close
        </Button>
        {can("bill.pay") && open && <Button onClick={() => onPay(bill)}>Pay</Button>}
      </DialogFooter>
    </DialogContent>
  );
}

function AccountForm({ account, onDone }: { account: BillAccount | null; onDone: () => void }) {
  const { householdId } = useHousehold();
  const refresh = useRefresh();
  const categories = useQuery({
    queryKey: [...moneyKeys.categories(householdId), "EXPENSE"],
    queryFn: () => moneyApi.categories(householdId, { kind: "EXPENSE" }),
  });
  const methods = useQuery({ queryKey: moneyKeys.methods(householdId), queryFn: () => moneyApi.paymentMethods(householdId) });
  const tree = categoryTree(categories.data ?? []);
  const utilities = tree.find((c) => c.name === "Utilities");
  const [form, setForm] = useState({
    provider_name: account?.provider_name ?? "",
    category_id: account?.category_id ?? "",
    subcategory_id: account?.subcategory_id ?? "",
    consumer_number: "",
    usual_amount: account?.usual_amount ? String(Number(account.usual_amount)) : "",
    due_day: String(account?.due_day ?? 10),
    payment_method_id: account?.payment_method_id ?? "",
    is_active: account?.is_active ?? true,
  });
  const categoryId = form.category_id || utilities?.id || "";
  const parent = tree.find((c) => c.id === categoryId);
  const save = useMutation({
    mutationFn: () => {
      const body = {
        provider_name: form.provider_name,
        category_id: categoryId,
        subcategory_id: form.subcategory_id || null,
        usual_amount: form.usual_amount || null,
        due_day: Number(form.due_day),
        payment_method_id: form.payment_method_id || null,
        is_active: form.is_active,
        ...(form.consumer_number && { consumer_number: form.consumer_number }),
      };
      return account ? billApi.updateAccount(householdId, account.id, body) : billApi.addAccount(householdId, body);
    },
    onSuccess: () => {
      refresh();
      onDone();
    },
  });
  const fieldError = (n: string) => (save.error instanceof ApiError ? save.error.fields[n]?.[0] : undefined);
  return (
    <DialogContent>
      <form
        className="flex min-h-0 flex-1 flex-col"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate();
        }}
      >
        <DialogHeader>
          <DialogTitle>{account ? `Edit ${account.provider_name}` : "New bill account"}</DialogTitle>
          <DialogDescription>A bill you pay every month. With a usual amount, each month&apos;s bill appears by itself.</DialogDescription>
        </DialogHeader>
        <DialogBody className="flex flex-col gap-4">
          <FormGrid>
            <FormField id="acc-name" label="Name" error={fieldError("provider_name")} className="col-span-full">
              <Input id="acc-name" required placeholder="Electricity - BSES" value={form.provider_name} onChange={(e) => setForm({ ...form, provider_name: e.target.value })} />
            </FormField>
            <FormField id="acc-category" label="Category" error={fieldError("category_id")}>
              <NativeSelect id="acc-category" required value={categoryId} onChange={(e) => setForm({ ...form, category_id: e.target.value, subcategory_id: "" })}>
                {tree.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField id="acc-sub" label="Subcategory" optional error={fieldError("subcategory_id")}>
              <NativeSelect id="acc-sub" value={form.subcategory_id} onChange={(e) => setForm({ ...form, subcategory_id: e.target.value })}>
                <option value="">None</option>
                {parent?.children.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField id="acc-amount" label="Usual amount (₹)" optional hint="Leave empty if it changes a lot; you then add each bill yourself." error={fieldError("usual_amount")}>
              <Input id="acc-amount" inputMode="decimal" value={form.usual_amount} onChange={(e) => setForm({ ...form, usual_amount: e.target.value.replace(/[^\d.]/g, "") })} />
            </FormField>
            <FormField id="acc-due" label="Due on day" error={fieldError("due_day")} hint="1 to 31. In shorter months the last day is used.">
              <Input id="acc-due" type="number" min={1} max={31} required value={form.due_day} onChange={(e) => setForm({ ...form, due_day: e.target.value })} />
            </FormField>
            <FormField id="acc-method" label="Usually paid with" optional>
              <NativeSelect id="acc-method" value={form.payment_method_id} onChange={(e) => setForm({ ...form, payment_method_id: e.target.value })}>
                <option value="">Not set</option>
                {(methods.data ?? []).map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.label}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField
              id="acc-number"
              label="Consumer / account number"
              optional
              hint={account?.consumer_number_masked ? `Saved as ${account.consumer_number_masked}. Type to replace it.` : "Only the last 4 digits are shown in lists."}
            >
              <Input id="acc-number" autoComplete="off" value={form.consumer_number} onChange={(e) => setForm({ ...form, consumer_number: e.target.value })} />
            </FormField>
          </FormGrid>
          {account && (
            <Checkbox id="acc-active" checked={form.is_active} onChange={(e) => setForm({ ...form, is_active: e.target.checked })} label="Still paying this bill (create monthly bills)" />
          )}
          <InlineError error={save.error instanceof ApiError && Object.keys(save.error.fields).length ? null : save.error} />
        </DialogBody>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onDone}>
            Cancel
          </Button>
          <Button type="submit" disabled={save.isPending}>
            {save.isPending ? "Saving…" : "Save"}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  );
}

function AddBillDialog({ month, accounts, onDone }: { month: string; accounts: BillAccount[]; onDone: () => void }) {
  const { householdId } = useHousehold();
  const refresh = useRefresh();
  const active = accounts.filter((a) => a.is_active);
  const [form, setForm] = useState({ account_id: active[0]?.id ?? "", billing_month: month, amount: "" });
  const save = useMutation({
    mutationFn: () => billApi.add(householdId, form),
    onSuccess: () => {
      refresh();
      onDone();
    },
  });
  return (
    <DialogContent size="sm">
      <form
        className="flex min-h-0 flex-1 flex-col"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate();
        }}
      >
        <DialogHeader>
          <DialogTitle>Add a bill</DialogTitle>
          <DialogDescription>For a bill whose amount changes each month, add it when it arrives.</DialogDescription>
        </DialogHeader>
        <DialogBody className="flex flex-col gap-4">
          <FormField id="bill-account" label="Bill account">
            <NativeSelect id="bill-account" required value={form.account_id} onChange={(e) => setForm({ ...form, account_id: e.target.value })}>
              {active.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.provider_name}
                </option>
              ))}
            </NativeSelect>
          </FormField>
          <FormField id="bill-month" label="Month">
            <Input id="bill-month" type="month" required value={form.billing_month.slice(0, 7)} onChange={(e) => setForm({ ...form, billing_month: `${e.target.value}-01` })} />
          </FormField>
          <FormField id="bill-new-amount" label="Amount (₹)">
            <Input id="bill-new-amount" inputMode="decimal" required value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value.replace(/[^\d.]/g, "") })} />
          </FormField>
          <InlineError error={save.error} />
        </DialogBody>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onDone}>
            Cancel
          </Button>
          <Button type="submit" disabled={save.isPending}>
            {save.isPending ? "Saving…" : "Add bill"}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  );
}
