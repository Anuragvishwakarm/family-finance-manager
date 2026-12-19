"use client";

/**
 * One loan (design W5, W6): what is owed, the next EMI, the repayment schedule
 * and payments. Paying, prepaying, a rate change and closing all show a
 * preview first.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarClock, Landmark, Pencil, Percent, PiggyBank, Receipt, Undo2 } from "lucide-react";
import { useParams } from "next/navigation";
import { useState } from "react";

import { ConfirmDialog } from "@/components/confirm-dialog";
import { DataTable } from "@/components/data-table";
import { InlineError } from "@/components/error-text";
import { FormField, FormGrid } from "@/components/form-field";
import { PageHeader, Section } from "@/components/layout/page-header";
import { InstallmentBadge, LOAN_TYPES, LoanIcon, LoanStatusBadge, RepaidBar, months, rate } from "@/components/money/loan-bits";
import { Segmented } from "@/components/money/segmented";
import { StatCard } from "@/components/stat-card";
import { ErrorState, ListSkeleton } from "@/components/states";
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
import {
  ApiError,
  householdApi,
  loanApi,
  moneyApi,
  type Loan,
  type LoanInstallment,
  type LoanPayment,
  type LoanType,
  type ScheduleChange,
} from "@/lib/api";
import { keys, useHousehold } from "@/lib/household";
import { formatINR, moneyKeys, shortDate, todayISO } from "@/lib/money";

type Action = "pay" | "prepay" | "rate" | "close" | "edit" | null;
const money = (v: string) => v.replace(/[^\d.]/g, "");

function useLoanMutation<T>(fn: (input: T) => Promise<unknown>, onDone?: () => void) {
  const { householdId } = useHousehold();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: moneyKeys.all(householdId) });
      onDone?.();
    },
  });
}

function fieldErrorOf(error: unknown) {
  return (n: string) => {
    const v = error instanceof ApiError ? error.fields[n]?.[0] : undefined;
    return typeof v === "string" ? v : undefined;
  };
}

function generalError(error: unknown) {
  return error instanceof ApiError && Object.keys(error.fields).length ? null : error;
}

export default function LoanPage() {
  const { loanId } = useParams<{ loanId: string }>();
  const { householdId, household, can } = useHousehold();
  const today = todayISO(household?.timezone);
  const [action, setAction] = useState<Action>(null);
  const [fullSchedule, setFullSchedule] = useState(false);
  const loan = useQuery({ queryKey: moneyKeys.loan(householdId, loanId), queryFn: () => loanApi.get(householdId, loanId) });
  const schedule = useQuery({
    queryKey: moneyKeys.loanSchedule(householdId, loanId, false),
    queryFn: () => loanApi.schedule(householdId, loanId),
  });
  const undo = useLoanMutation((p: LoanPayment) => loanApi.voidPayment(householdId, loanId, p.id));

  if (loan.isPending) return <ListSkeleton />;
  if (loan.isError) return <ErrorState error={loan.error} onRetry={() => loan.refetch()} />;
  const l = loan.data;
  const f = l.figures;
  const active = l.status === "ACTIVE";
  const next = f.next_installment;
  const rows = schedule.data ?? [];
  const firstOpen = rows.findIndex((r) => r.status !== "PAID");
  const start = Math.max(0, (firstOpen === -1 ? rows.length : firstOpen) - 3);
  const shown = fullSchedule ? rows : rows.slice(start, start + 15);
  const payments = l.payments ?? [];
  const latest = payments.find((p) => !p.is_void);

  return (
    <>
      <PageHeader
        back={{ href: `/${householdId}/loans`, label: "Loans & EMI" }}
        title={
          <span className="flex items-center gap-3">
            <LoanIcon type={l.loan_type} className="hidden sm:flex" />
            {l.label}
          </span>
        }
        description={
          <>
            {rate(l.annual_rate)} {l.interest_method === "FLAT" ? "flat rate" : "reducing balance"} · EMI {formatINR(l.emi_amount)} on the{" "}
            {l.emi_day}
            {l.account_last4 && ` · account ••${l.account_last4}`}
            {l.borrower_name && ` · ${l.borrower_name}`}
          </>
        }
        actions={
          <>
            {active && can("loan.pay") && next && <Button onClick={() => setAction("pay")}>Pay EMI</Button>}
            {active && can("loan.manage") && l.interest_method === "REDUCING" && (
              <>
                <Button variant="outline" onClick={() => setAction("prepay")}>
                  <PiggyBank aria-hidden /> Prepay
                </Button>
                <Button variant="outline" onClick={() => setAction("rate")}>
                  <Percent aria-hidden /> Rate change
                </Button>
              </>
            )}
            {active && can("loan.manage") && (
              <Button variant="outline" onClick={() => setAction("close")}>
                Close loan
              </Button>
            )}
            {can("loan.manage") && (
              <Button variant="ghost" size="icon-sm" aria-label="Edit loan details" onClick={() => setAction("edit")}>
                <Pencil aria-hidden />
              </Button>
            )}
          </>
        }
      />

      <div className="grid-auto-fit gap-3 [--min:9.5rem] sm:gap-4 md:[--min:12rem]">
        <StatCard label="Still owed" value={formatINR(f.outstanding, { whole: true })} hint={`of ${formatINR(l.opening_outstanding, { whole: true })}${l.is_running ? " when added" : ""}`} icon={Landmark} />
        <StatCard label="Interest paid" value={formatINR(f.interest_paid, { whole: true })} hint={active ? `${formatINR(f.remaining_interest, { whole: true })} still to come` : "Total"} icon={Receipt} tone="warning" />
        <StatCard label="EMIs" value={`${f.paid_count} paid`} hint={active ? `${f.remaining_count} left (${months(f.remaining_count)})` : undefined} icon={CalendarClock} tone="info" />
        <StatCard
          label={active ? "Last EMI" : "Closed on"}
          value={active ? (f.closure_date ? shortDate(f.closure_date) : "–") : l.closed_on ? shortDate(l.closed_on) : "–"}
          hint={active ? "If you pay as scheduled" : <LoanStatusBadge loan={l} />}
          icon={PiggyBank}
          tone="success"
        />
      </div>

      <Card className="flex flex-col gap-3 p-4 sm:p-5">
        <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
          <span className="font-semibold">{f.percent_repaid}% repaid</span>
          <span className="text-muted-foreground tabular-nums">
            {formatINR(f.principal_paid, { whole: true })} principal repaid
          </span>
        </div>
        <RepaidBar percent={f.percent_repaid} label="Loan repaid" />
        {active && next && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-md bg-muted px-3 py-2.5 text-sm">
            <span>
              Next: <span className="font-semibold">EMI {next.installment_no}</span>, {formatINR(Number(next.emi_amount) - Number(next.paid))} on{" "}
              {shortDate(next.due_date)} <InstallmentBadge row={next} today={today} />
            </span>
            <span className="text-xs text-muted-foreground tabular-nums">
              Interest {formatINR(next.interest_component)} + principal {formatINR(next.principal_component)}
            </span>
          </div>
        )}
      </Card>

      <Section
        title="Repayment schedule"
        description={fullSchedule ? `All ${rows.length} instalments.` : "Recent and upcoming instalments."}
        actions={
          rows.length > shown.length || fullSchedule ? (
            <Button variant="outline" size="sm" onClick={() => setFullSchedule(!fullSchedule)}>
              {fullSchedule ? "Show fewer" : `Show all ${rows.length}`}
            </Button>
          ) : undefined
        }
      >
        <Card className="overflow-hidden">
          {schedule.isPending ? (
            <ListSkeleton rows={4} />
          ) : (
            <DataTable
              caption="Repayment schedule"
              rows={shown}
              rowKey={(r) => r.id}
              columns={[
                { key: "no", header: "#", cell: (r) => <span className="tabular-nums text-muted-foreground">{r.installment_no}</span> },
                { key: "due", header: "Due", cell: (r) => <span className="whitespace-nowrap">{shortDate(r.due_date)}</span> },
                { key: "emi", header: "EMI", align: "right", cell: (r) => <span className="font-semibold tabular-nums">{formatINR(r.emi_amount)}</span> },
                { key: "principal", header: "Principal", align: "right", hideBelow: "md", cell: (r) => <span className="tabular-nums">{formatINR(r.principal_component)}</span> },
                { key: "interest", header: "Interest", align: "right", hideBelow: "md", cell: (r) => <span className="tabular-nums">{formatINR(r.interest_component)}</span> },
                { key: "balance", header: "Balance after", align: "right", hideBelow: "lg", cell: (r) => <span className="tabular-nums text-muted-foreground">{formatINR(r.closing_balance, { whole: true })}</span> },
                { key: "status", header: "Status", cell: (r) => <InstallmentBadge row={r} today={today} /> },
              ]}
              mobileRow={(r) => (
                <div className="flex flex-col gap-1">
                  <div className="flex items-center justify-between gap-3">
                    <span className="font-semibold">
                      <span className="text-muted-foreground">#{r.installment_no}</span> {shortDate(r.due_date)}
                    </span>
                    <span className="font-semibold tabular-nums">{formatINR(r.emi_amount)}</span>
                  </div>
                  <div className="flex items-center justify-between gap-3 text-xs text-muted-foreground">
                    <InstallmentBadge row={r} today={today} />
                    <span className="tabular-nums">
                      Int {formatINR(r.interest_component, { whole: true })} · Prin {formatINR(r.principal_component, { whole: true })}
                    </span>
                  </div>
                </div>
              )}
            />
          )}
        </Card>
      </Section>

      <Section title="Payments" description="Interest and charges count as expenses; principal is debt repaid.">
        <Card className="overflow-hidden">
          {payments.length === 0 ? (
            <p className="p-5 text-sm text-muted-foreground">No payments recorded yet.</p>
          ) : (
            <DataTable
              caption="Loan payments"
              rows={payments}
              rowKey={(p) => p.id}
              columns={[
                { key: "date", header: "Date", cell: (p) => <span className="whitespace-nowrap">{shortDate(p.payment_date)}</span> },
                { key: "type", header: "Type", cell: (p) => <PaymentLabel p={p} /> },
                { key: "amount", header: "Amount", align: "right", cell: (p) => <span className={p.is_void ? "line-through text-subtle-foreground tabular-nums" : "font-semibold tabular-nums"}>{formatINR(p.amount)}</span> },
                { key: "principal", header: "Principal", align: "right", hideBelow: "md", cell: (p) => <span className="tabular-nums">{formatINR(p.principal_amount)}</span> },
                { key: "interest", header: "Interest + charges", align: "right", hideBelow: "md", cell: (p) => <span className="tabular-nums">{formatINR(Number(p.interest_amount) + Number(p.charges_amount))}</span> },
                { key: "undo", header: <span className="sr-only">Actions</span>, align: "right", cell: (p) => <UndoButton p={p} latest={latest} undo={undo} /> },
              ]}
              mobileRow={(p) => (
                <div className="flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <div className="font-semibold">{shortDate(p.payment_date)}</div>
                    <PaymentLabel p={p} />
                  </div>
                  <div className="flex items-center gap-2">
                    <span className={p.is_void ? "line-through text-subtle-foreground tabular-nums" : "font-semibold tabular-nums"}>{formatINR(p.amount)}</span>
                    <UndoButton p={p} latest={latest} undo={undo} />
                  </div>
                </div>
              )}
            />
          )}
        </Card>
        {(l.rate_changes?.length ?? 0) > 0 && (
          <Card className="p-4 text-sm sm:p-5">
            <h3 className="mb-2 font-semibold">Rate changes</h3>
            <ul className="flex flex-col gap-1 text-muted-foreground">
              {l.rate_changes!.map((r) => (
                <li key={r.id}>
                  From {shortDate(r.effective_date)}: {rate(r.old_rate)} → <span className="font-semibold text-foreground">{rate(r.new_rate)}</span>,{" "}
                  {r.keep === "EMI" ? "EMI kept, tenure changed" : "tenure kept, EMI changed"}
                </li>
              ))}
            </ul>
          </Card>
        )}
      </Section>

      <Dialog open={action !== null} onOpenChange={(o) => !o && setAction(null)}>
        {action === "pay" && next && <PayEmiDialog loan={l} row={next} today={today} onDone={() => setAction(null)} />}
        {action === "prepay" && <PrepayDialog loan={l} today={today} onDone={() => setAction(null)} />}
        {action === "rate" && <RateDialog loan={l} defaultDate={next?.due_date ?? today} onDone={() => setAction(null)} />}
        {action === "close" && <CloseDialog loan={l} today={today} onDone={() => setAction(null)} />}
        {action === "edit" && <EditDialog loan={l} onDone={() => setAction(null)} />}
      </Dialog>
    </>
  );
}

const PAYMENT_LABELS: Record<LoanPayment["payment_type"], string> = {
  EMI: "EMI",
  PREPAYMENT: "Prepayment",
  FORECLOSURE: "Closed early",
  CHARGES: "Charges",
};

function PaymentLabel({ p }: { p: LoanPayment }) {
  return (
    <span className="flex flex-wrap items-center gap-1.5 text-sm">
      {PAYMENT_LABELS[p.payment_type]}
      {p.installment_no && <span className="text-muted-foreground">#{p.installment_no}</span>}
      {p.split_source === "USER_OVERRIDE" && <Badge variant="info">Bank split</Badge>}
      {p.prepayment_option === "REDUCE_TENURE" && <Badge variant="muted">Fewer EMIs</Badge>}
      {p.prepayment_option === "REDUCE_EMI" && <Badge variant="muted">Lower EMI</Badge>}
      {p.is_void && <Badge variant="danger">Undone</Badge>}
    </span>
  );
}

function UndoButton({
  p,
  latest,
  undo,
}: {
  p: LoanPayment;
  latest?: LoanPayment;
  undo: ReturnType<typeof useLoanMutation<LoanPayment>>;
}) {
  const { can } = useHousehold();
  if (!can("loan.pay") || p.is_void || latest?.id !== p.id) return null;
  return (
    <ConfirmDialog
      trigger={
        <Button size="sm" variant="ghost" aria-label={`Undo payment of ${formatINR(p.amount)}`}>
          <Undo2 aria-hidden />
        </Button>
      }
      title="Undo this payment?"
      description={`${PAYMENT_LABELS[p.payment_type]} of ${formatINR(p.amount)} on ${shortDate(p.payment_date)}. Its expense and principal entries are voided and the schedule goes back to how it was.`}
      confirmLabel="Undo payment"
      pendingLabel="Undoing…"
      isPending={undo.isPending}
      error={undo.error}
      onConfirm={() => undo.mutateAsync(p)}
    />
  );
}

function usePaymentMethods() {
  const { householdId } = useHousehold();
  return useQuery({ queryKey: moneyKeys.methods(householdId), queryFn: () => moneyApi.paymentMethods(householdId) }).data ?? [];
}

function PayEmiDialog({ loan, row, today, onDone }: { loan: Loan; row: LoanInstallment; today: string; onDone: () => void }) {
  const { householdId } = useHousehold();
  const methods = usePaymentMethods();
  const due = (Number(row.emi_amount) - Number(row.paid)).toFixed(2);
  const [f, setF] = useState({
    payment_date: row.due_date <= today ? row.due_date : today,
    override: false,
    principal: row.principal_component,
    interest: row.interest_component,
    charges: "",
    method: loan.payment_method_id ?? "",
    reference: "",
  });
  const set = (patch: Partial<typeof f>) => setF({ ...f, ...patch });
  const total = (Number(f.principal) + Number(f.interest) + Number(f.charges || 0)).toFixed(2);
  const pay = useLoanMutation(
    () =>
      loanApi.pay(householdId, loan.id, {
        installment_id: row.id,
        payment_date: f.payment_date,
        ...(f.override
          ? { principal_amount: f.principal || "0", interest_amount: f.interest || "0", charges_amount: f.charges || "0" }
          : {}),
        payment_method_id: f.method || null,
        reference_no: f.reference,
      }),
    onDone,
  );
  const err = fieldErrorOf(pay.error);
  return (
    <DialogContent>
      <form className="flex min-h-0 flex-1 flex-col" onSubmit={(e) => { e.preventDefault(); pay.mutate(undefined); }}>
        <DialogHeader>
          <DialogTitle>Pay EMI {row.installment_no}</DialogTitle>
          <DialogDescription>
            {loan.label}, due {shortDate(row.due_date)}. Interest is recorded as an expense, principal as debt repaid.
          </DialogDescription>
        </DialogHeader>
        <DialogBody className="flex flex-col gap-4">
          <dl className="grid grid-cols-3 gap-2 rounded-md bg-muted p-3 text-sm">
            <div>
              <dt className="text-muted-foreground">Amount</dt>
              <dd className="font-heading text-lg font-semibold tabular-nums">{formatINR(f.override ? total : due)}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Interest</dt>
              <dd className="font-semibold tabular-nums">{formatINR(f.interest)}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Principal</dt>
              <dd className="font-semibold tabular-nums">{formatINR(f.principal)}</dd>
            </div>
          </dl>
          <Checkbox id="pay-override" checked={f.override} onChange={(e) => set({ override: e.target.checked })} label="My bank statement shows a different split" />
          {f.override && (
            <FormGrid>
              <FormField id="pay-principal" label="Principal (₹)" error={err("principal_amount")}>
                <Input id="pay-principal" inputMode="decimal" value={f.principal} onChange={(e) => set({ principal: money(e.target.value) })} />
              </FormField>
              <FormField id="pay-interest" label="Interest (₹)" error={err("interest_amount")}>
                <Input id="pay-interest" inputMode="decimal" value={f.interest} onChange={(e) => set({ interest: money(e.target.value) })} />
              </FormField>
              <FormField id="pay-charges" label="Late fee or charges (₹)" optional>
                <Input id="pay-charges" inputMode="decimal" value={f.charges} onChange={(e) => set({ charges: money(e.target.value) })} />
              </FormField>
            </FormGrid>
          )}
          <FormGrid>
            <FormField id="pay-date" label="Paid on" error={err("payment_date")}>
              <Input id="pay-date" type="date" max={today} required value={f.payment_date} onChange={(e) => set({ payment_date: e.target.value })} />
            </FormField>
            <FormField id="pay-method" label="Paid from" optional>
              <NativeSelect id="pay-method" value={f.method} onChange={(e) => set({ method: e.target.value })}>
                <option value="">Not set</option>
                {methods.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.label}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField id="pay-ref" label="Reference no." optional className="col-span-full">
              <Input id="pay-ref" value={f.reference} onChange={(e) => set({ reference: e.target.value })} />
            </FormField>
          </FormGrid>
          <InlineError error={generalError(pay.error)} />
        </DialogBody>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onDone}>
            Cancel
          </Button>
          <Button type="submit" disabled={pay.isPending}>
            {pay.isPending ? "Saving…" : "Mark as paid"}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  );
}

function ChangeSummary({ c, saved }: { c: ScheduleChange; saved?: string }) {
  const diff = saved ?? (c.interest_change ? String(-Number(c.interest_change)) : undefined);
  return (
    <dl className="grid grid-cols-2 gap-3 rounded-md border bg-muted/40 p-4 text-sm" aria-live="polite">
      <div>
        <dt className="text-muted-foreground">EMI</dt>
        <dd className="font-semibold tabular-nums">
          {formatINR(c.old_emi)} → {formatINR(c.new_emi)}
        </dd>
      </div>
      <div>
        <dt className="text-muted-foreground">EMIs left</dt>
        <dd className="font-semibold tabular-nums">
          {c.old_months} → {c.new_months}
        </dd>
      </div>
      <div>
        <dt className="text-muted-foreground">Last EMI</dt>
        <dd className="font-semibold">
          {shortDate(c.old_closure_date)} → {c.new_closure_date ? shortDate(c.new_closure_date) : "–"}
        </dd>
      </div>
      {diff !== undefined && (
        <div>
          <dt className="text-muted-foreground">{Number(diff) >= 0 ? "Interest saved" : "Extra interest"}</dt>
          <dd className={Number(diff) >= 0 ? "font-semibold text-success tabular-nums" : "font-semibold text-destructive tabular-nums"}>
            {formatINR(Math.abs(Number(diff)), { whole: true })}
          </dd>
        </div>
      )}
    </dl>
  );
}

function PrepayDialog({ loan, today, onDone }: { loan: Loan; today: string; onDone: () => void }) {
  const { householdId } = useHousehold();
  const methods = usePaymentMethods();
  const [f, setF] = useState({ amount: "", option: "REDUCE_TENURE", payment_date: today, charges: "", method: loan.payment_method_id ?? "", reference: "" });
  const set = (patch: Partial<typeof f>) => {
    setF({ ...f, ...patch });
    preview.reset();
  };
  const body = (previewOnly: boolean) => ({
    amount: f.amount,
    prepayment_option: f.option,
    payment_date: f.payment_date,
    charges_amount: f.charges || "0",
    payment_method_id: f.method || null,
    reference_no: f.reference,
    preview: previewOnly,
  });
  const preview = useMutation({ mutationFn: () => loanApi.prepay(householdId, loan.id, body(true)) });
  const save = useLoanMutation(() => loanApi.prepay(householdId, loan.id, body(false)), onDone);
  const err = fieldErrorOf(preview.error ?? save.error);
  return (
    <DialogContent>
      <form
        className="flex min-h-0 flex-1 flex-col"
        onSubmit={(e) => {
          e.preventDefault();
          if (preview.data) save.mutate(undefined);
          else preview.mutate();
        }}
      >
        <DialogHeader>
          <DialogTitle>Prepay {loan.label}</DialogTitle>
          <DialogDescription>
            An extra payment that goes fully towards principal. Still owed: {formatINR(loan.figures.outstanding)}.
          </DialogDescription>
        </DialogHeader>
        <DialogBody className="flex flex-col gap-4">
          <FormGrid>
            <FormField id="pre-amount" label="Prepayment (₹)" error={err("amount")}>
              <Input id="pre-amount" required inputMode="decimal" value={f.amount} onChange={(e) => set({ amount: money(e.target.value) })} />
            </FormField>
            <FormField id="pre-date" label="Paid on" error={err("payment_date")}>
              <Input id="pre-date" type="date" max={today} required value={f.payment_date} onChange={(e) => set({ payment_date: e.target.value })} />
            </FormField>
          </FormGrid>
          <div className="flex flex-col gap-1.5">
            <span className="text-sm font-medium">After prepaying</span>
            <Segmented
              label="After prepaying"
              value={f.option}
              onChange={(option) => set({ option })}
              options={[
                { value: "REDUCE_TENURE", label: "Fewer EMIs" },
                { value: "REDUCE_EMI", label: "Lower EMI" },
              ]}
            />
            <span className="text-xs text-muted-foreground">Fewer EMIs usually saves more interest.</span>
          </div>
          <FormGrid>
            <FormField id="pre-charges" label="Prepayment charges (₹)" optional>
              <Input id="pre-charges" inputMode="decimal" value={f.charges} onChange={(e) => set({ charges: money(e.target.value) })} />
            </FormField>
            <FormField id="pre-method" label="Paid from" optional>
              <NativeSelect id="pre-method" value={f.method} onChange={(e) => set({ method: e.target.value })}>
                <option value="">Not set</option>
                {methods.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.label}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
          </FormGrid>
          {preview.data && <ChangeSummary c={preview.data.preview} saved={preview.data.preview.interest_saved} />}
          <InlineError error={generalError(preview.error ?? save.error)} />
        </DialogBody>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onDone}>
            Cancel
          </Button>
          <Button type="submit" disabled={preview.isPending || save.isPending || !f.amount}>
            {preview.data ? (save.isPending ? "Saving…" : "Confirm prepayment") : preview.isPending ? "Working out…" : "Preview"}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  );
}

function RateDialog({ loan, defaultDate, onDone }: { loan: Loan; defaultDate: string; onDone: () => void }) {
  const { householdId } = useHousehold();
  const [f, setF] = useState({ effective_date: defaultDate, new_rate: "", keep: "EMI" as "EMI" | "TENURE" });
  const set = (patch: Partial<typeof f>) => {
    setF({ ...f, ...patch });
    preview.reset();
  };
  const preview = useMutation({ mutationFn: () => loanApi.changeRate(householdId, loan.id, { ...f, preview: true }) });
  const save = useLoanMutation(() => loanApi.changeRate(householdId, loan.id, f), onDone);
  const err = fieldErrorOf(preview.error ?? save.error);
  return (
    <DialogContent>
      <form
        className="flex min-h-0 flex-1 flex-col"
        onSubmit={(e) => {
          e.preventDefault();
          if (preview.data) save.mutate(undefined);
          else preview.mutate();
        }}
      >
        <DialogHeader>
          <DialogTitle>Interest rate changed</DialogTitle>
          <DialogDescription>
            For floating-rate loans. Now {rate(loan.annual_rate)}. EMIs already paid stay as they were.
          </DialogDescription>
        </DialogHeader>
        <DialogBody className="flex flex-col gap-4">
          <FormGrid>
            <FormField id="rate-new" label="New rate (% a year)" error={err("new_rate")}>
              <Input id="rate-new" required inputMode="decimal" value={f.new_rate} onChange={(e) => set({ new_rate: money(e.target.value) })} />
            </FormField>
            <FormField id="rate-date" label="From EMI due on or after" error={err("effective_date")}>
              <Input id="rate-date" type="date" required value={f.effective_date} onChange={(e) => set({ effective_date: e.target.value })} />
            </FormField>
          </FormGrid>
          <div className="flex flex-col gap-1.5">
            <span className="text-sm font-medium">What the bank changed</span>
            <Segmented
              label="What the bank changed"
              value={f.keep}
              onChange={(keep) => set({ keep })}
              options={[
                { value: "EMI", label: "Number of EMIs" },
                { value: "TENURE", label: "EMI amount" },
              ]}
            />
            <span className="text-xs text-muted-foreground">Most banks keep the EMI and change the number of EMIs.</span>
          </div>
          {preview.data && <ChangeSummary c={preview.data.preview} />}
          <InlineError error={generalError(preview.error ?? save.error)} />
        </DialogBody>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onDone}>
            Cancel
          </Button>
          <Button type="submit" disabled={preview.isPending || save.isPending || !f.new_rate}>
            {preview.data ? (save.isPending ? "Saving…" : "Confirm new rate") : preview.isPending ? "Working out…" : "Preview"}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  );
}

function CloseDialog({ loan, today, onDone }: { loan: Loan; today: string; onDone: () => void }) {
  const { householdId } = useHousehold();
  const methods = usePaymentMethods();
  const [f, setF] = useState({ payment_date: today, interest: "", charges: "", method: loan.payment_method_id ?? "", reference: "" });
  const set = (patch: Partial<typeof f>) => {
    setF({ ...f, ...patch });
    preview.reset();
  };
  const body = (previewOnly: boolean) => ({
    payment_date: f.payment_date,
    interest_amount: f.interest || "0",
    charges_amount: f.charges || "0",
    payment_method_id: f.method || null,
    reference_no: f.reference,
    preview: previewOnly,
  });
  const preview = useMutation({ mutationFn: () => loanApi.close(householdId, loan.id, body(true)) });
  const save = useLoanMutation(() => loanApi.close(householdId, loan.id, body(false)), onDone);
  const p = preview.data?.preview;
  return (
    <DialogContent>
      <form
        className="flex min-h-0 flex-1 flex-col"
        onSubmit={(e) => {
          e.preventDefault();
          if (p) save.mutate(undefined);
          else preview.mutate();
        }}
      >
        <DialogHeader>
          <DialogTitle>Close {loan.label}</DialogTitle>
          <DialogDescription>
            Repay everything that is left (foreclosure). Use the figures from the bank&apos;s closure letter.
          </DialogDescription>
        </DialogHeader>
        <DialogBody className="flex flex-col gap-4">
          <FormGrid>
            <FormField id="close-date" label="Paid on">
              <Input id="close-date" type="date" max={today} required value={f.payment_date} onChange={(e) => set({ payment_date: e.target.value })} />
            </FormField>
            <FormField id="close-interest" label="Interest to date (₹)" optional>
              <Input id="close-interest" inputMode="decimal" value={f.interest} onChange={(e) => set({ interest: money(e.target.value) })} />
            </FormField>
            <FormField id="close-charges" label="Foreclosure charges (₹)" optional>
              <Input id="close-charges" inputMode="decimal" value={f.charges} onChange={(e) => set({ charges: money(e.target.value) })} />
            </FormField>
            <FormField id="close-method" label="Paid from" optional>
              <NativeSelect id="close-method" value={f.method} onChange={(e) => set({ method: e.target.value })}>
                <option value="">Not set</option>
                {methods.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.label}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
          </FormGrid>
          {p && (
            <dl className="grid grid-cols-2 gap-3 rounded-md border bg-muted/40 p-4 text-sm" aria-live="polite">
              <div>
                <dt className="text-muted-foreground">Principal</dt>
                <dd className="font-semibold tabular-nums">{formatINR(p.principal)}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Interest + charges</dt>
                <dd className="font-semibold tabular-nums">{formatINR(Number(p.interest) + Number(p.charges))}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Total to pay</dt>
                <dd className="font-heading text-lg font-semibold tabular-nums">{formatINR(p.total)}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Interest saved</dt>
                <dd className="font-semibold text-success tabular-nums">{formatINR(p.interest_saved, { whole: true })}</dd>
              </div>
            </dl>
          )}
          <InlineError error={preview.error ?? save.error} />
        </DialogBody>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onDone}>
            Cancel
          </Button>
          <Button type="submit" variant={p ? "destructive" : "default"} disabled={preview.isPending || save.isPending}>
            {p ? (save.isPending ? "Closing…" : "Confirm and close loan") : preview.isPending ? "Working out…" : "Preview"}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  );
}

function EditDialog({ loan, onDone }: { loan: Loan; onDone: () => void }) {
  const { householdId } = useHousehold();
  const people = useQuery({ queryKey: keys.people(householdId), queryFn: () => householdApi.people(householdId) });
  const methods = usePaymentMethods();
  const [f, setF] = useState({
    loan_type: loan.loan_type,
    lender_name: loan.lender_name,
    account_last4: loan.account_last4,
    borrower_person_id: loan.borrower_person_id ?? "",
    payment_method_id: loan.payment_method_id ?? "",
    notes: loan.notes,
  });
  const set = (patch: Partial<typeof f>) => setF({ ...f, ...patch });
  const save = useLoanMutation(
    () =>
      loanApi.update(householdId, loan.id, {
        ...f,
        borrower_person_id: f.borrower_person_id || null,
        payment_method_id: f.payment_method_id || null,
        version: loan.version,
      }),
    onDone,
  );
  const err = fieldErrorOf(save.error);
  return (
    <DialogContent>
      <form className="flex min-h-0 flex-1 flex-col" onSubmit={(e) => { e.preventDefault(); save.mutate(undefined); }}>
        <DialogHeader>
          <DialogTitle>Edit loan details</DialogTitle>
          <DialogDescription>Amounts and rate change through payments, prepayments and rate changes, so the schedule stays right.</DialogDescription>
        </DialogHeader>
        <DialogBody className="flex flex-col gap-4">
          <FormGrid>
            <FormField id="edit-type" label="Type">
              <NativeSelect id="edit-type" value={f.loan_type} onChange={(e) => set({ loan_type: e.target.value as LoanType })}>
                {LOAN_TYPES.map((t) => (
                  <option key={t.value} value={t.value}>
                    {t.label}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField id="edit-lender" label="Bank or lender" error={err("lender_name")}>
              <Input id="edit-lender" required value={f.lender_name} onChange={(e) => set({ lender_name: e.target.value })} />
            </FormField>
            <FormField id="edit-last4" label="Account, last 4 digits" optional error={err("account_last4")}>
              <Input id="edit-last4" inputMode="numeric" maxLength={4} value={f.account_last4} onChange={(e) => set({ account_last4: e.target.value.replace(/\D/g, "") })} />
            </FormField>
            <FormField id="edit-borrower" label="Whose loan" optional>
              <NativeSelect id="edit-borrower" value={f.borrower_person_id} onChange={(e) => set({ borrower_person_id: e.target.value })}>
                <option value="">Family</option>
                {(people.data ?? []).map((x) => (
                  <option key={x.id} value={x.id}>
                    {x.name}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField id="edit-method" label="EMI paid from" optional>
              <NativeSelect id="edit-method" value={f.payment_method_id} onChange={(e) => set({ payment_method_id: e.target.value })}>
                <option value="">Not set</option>
                {methods.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.label}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField id="edit-notes" label="Notes" optional className="col-span-full">
              <Input id="edit-notes" value={f.notes} onChange={(e) => set({ notes: e.target.value })} />
            </FormField>
          </FormGrid>
          <InlineError error={generalError(save.error)} />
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
