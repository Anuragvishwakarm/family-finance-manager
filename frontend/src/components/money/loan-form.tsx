"use client";

/**
 * Add a loan (design W5): a new loan, or one that is "already running" where
 * you enter what is still owed today. The EMI and schedule are previewed live
 * so you can compare with the bank before saving.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { InlineError } from "@/components/error-text";
import { FormField, FormGrid } from "@/components/form-field";
import { LOAN_TYPES, months, rate } from "@/components/money/loan-bits";
import { Segmented } from "@/components/money/segmented";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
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
import { ApiError, householdApi, loanApi, moneyApi, type Loan, type LoanInput, type LoanType } from "@/lib/api";
import { keys, useHousehold } from "@/lib/household";
import { formatINR, moneyKeys, shortDate, todayISO } from "@/lib/money";

const money = (v: string) => v.replace(/[^\d.]/g, "");

function useDebounced<T>(value: T, ms = 400) {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setDebounced(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return debounced;
}

export function AddLoanDialog({ onDone, onCancel }: { onDone: (loan: Loan) => void; onCancel: () => void }) {
  const { householdId, household } = useHousehold();
  const queryClient = useQueryClient();
  const today = todayISO(household?.timezone);
  const people = useQuery({ queryKey: keys.people(householdId), queryFn: () => householdApi.people(householdId) });
  const methods = useQuery({ queryKey: moneyKeys.methods(householdId), queryFn: () => moneyApi.paymentMethods(householdId) });
  const [f, setF] = useState({
    mode: "running" as "running" | "new",
    loan_type: "HOME" as LoanType,
    lender_name: "",
    account_last4: "",
    borrower_person_id: "",
    payment_method_id: "",
    principal_amount: "",
    opening_outstanding: "",
    annual_rate: "",
    interest_method: "REDUCING" as "REDUCING" | "FLAT",
    tenure_months: "",
    emi_amount: "",
    first_emi_date: "",
    disbursement_date: today,
    record_disbursement: false,
  });
  const set = (patch: Partial<typeof f>) => setF({ ...f, ...patch });
  const running = f.mode === "running";

  const body: LoanInput = {
    loan_type: f.loan_type,
    lender_name: f.lender_name,
    account_last4: f.account_last4,
    borrower_person_id: f.borrower_person_id || null,
    payment_method_id: f.payment_method_id || null,
    principal_amount: f.principal_amount,
    is_running: running,
    ...(running && { opening_outstanding: f.opening_outstanding }),
    annual_rate: f.annual_rate,
    interest_method: f.interest_method,
    tenure_months: Number(f.tenure_months),
    emi_amount: f.emi_amount || null,
    first_emi_date: f.first_emi_date,
    ...(!running && { disbursement_date: f.disbursement_date || null, record_disbursement: f.record_disbursement }),
  };
  const ready =
    Number(f.principal_amount) > 0 &&
    f.annual_rate !== "" &&
    Number(f.tenure_months) > 0 &&
    !!f.first_emi_date &&
    (!running || Number(f.opening_outstanding) > 0);
  const previewBody = useDebounced(ready ? body : null);
  const preview = useQuery({
    queryKey: ["household", householdId, "loan-preview", previewBody],
    queryFn: () => loanApi.preview(householdId, previewBody!),
    enabled: previewBody !== null,
    retry: false,
  });

  const save = useMutation({
    mutationFn: () => loanApi.create(householdId, body),
    onSuccess: (loan) => {
      queryClient.invalidateQueries({ queryKey: moneyKeys.all(householdId) });
      onDone(loan);
    },
  });
  const fieldError = (n: string) => {
    const err = save.error instanceof ApiError ? save.error : preview.error instanceof ApiError ? preview.error : null;
    const v = err?.fields[n]?.[0];
    return typeof v === "string" ? v : undefined;
  };
  const p = preview.data;
  const emiDiffers = p && f.emi_amount && f.interest_method === "REDUCING" && Number(f.emi_amount) !== Number(p.suggested_emi);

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
          <DialogTitle>Add a loan</DialogTitle>
          <DialogDescription>
            We work out the EMI and the full repayment schedule. Check it against your bank statement before saving.
          </DialogDescription>
        </DialogHeader>
        <DialogBody className="flex flex-col gap-5">
          <Segmented
            label="Loan status"
            value={f.mode}
            onChange={(mode) => set({ mode })}
            options={[
              { value: "running", label: "Already paying EMIs" },
              { value: "new", label: "New loan" },
            ]}
            className="w-full sm:w-auto"
          />
          <FormGrid>
            <FormField id="loan-type" label="Type">
              <NativeSelect id="loan-type" value={f.loan_type} onChange={(e) => set({ loan_type: e.target.value as LoanType })}>
                {LOAN_TYPES.map((t) => (
                  <option key={t.value} value={t.value}>
                    {t.label}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField id="loan-lender" label="Bank or lender" error={fieldError("lender_name")}>
              <Input id="loan-lender" required placeholder="SBI, HDFC Bank, Bajaj Finance" value={f.lender_name} onChange={(e) => set({ lender_name: e.target.value })} />
            </FormField>
            <FormField id="loan-principal" label="Original loan amount (₹)" error={fieldError("principal_amount")}>
              <Input id="loan-principal" required inputMode="decimal" value={f.principal_amount} onChange={(e) => set({ principal_amount: money(e.target.value) })} />
            </FormField>
            {running && (
              <FormField id="loan-outstanding" label="Still owed today (₹)" error={fieldError("opening_outstanding")} hint="Principal outstanding, from your latest statement.">
                <Input id="loan-outstanding" required inputMode="decimal" value={f.opening_outstanding} onChange={(e) => set({ opening_outstanding: money(e.target.value) })} />
              </FormField>
            )}
            <FormField id="loan-rate" label="Interest rate (% a year)" error={fieldError("annual_rate")}>
              <Input id="loan-rate" required inputMode="decimal" placeholder="8.75" value={f.annual_rate} onChange={(e) => set({ annual_rate: money(e.target.value) })} />
            </FormField>
            <FormField id="loan-method" label="Interest type" hint={f.interest_method === "FLAT" ? "Interest on the full amount for the whole loan. Common for phones and appliances." : "Interest only on what is still owed. Most bank loans."}>
              <NativeSelect id="loan-method" value={f.interest_method} onChange={(e) => set({ interest_method: e.target.value as "REDUCING" | "FLAT" })}>
                <option value="REDUCING">Reducing balance</option>
                <option value="FLAT">Flat rate</option>
              </NativeSelect>
            </FormField>
            <FormField id="loan-tenure" label={running ? "EMIs left (months)" : "Tenure (months)"} error={fieldError("tenure_months")} hint={Number(f.tenure_months) > 0 ? months(Number(f.tenure_months)) : undefined}>
              <Input id="loan-tenure" required type="number" min={1} max={600} value={f.tenure_months} onChange={(e) => set({ tenure_months: e.target.value })} />
            </FormField>
            <FormField id="loan-first" label={running ? "Next EMI date" : "First EMI date"} error={fieldError("first_emi_date")} hint="EMIs then fall on the same day every month.">
              <Input id="loan-first" required type="date" value={f.first_emi_date} onChange={(e) => set({ first_emi_date: e.target.value })} />
            </FormField>
            {f.interest_method === "REDUCING" && (
              <FormField id="loan-emi" label="EMI from the bank (₹)" optional error={fieldError("emi_amount")} hint={p ? `We calculate ${formatINR(p.suggested_emi)}. Enter the bank's figure only if it is different.` : "Leave empty to use our calculation."}>
                <Input id="loan-emi" inputMode="decimal" value={f.emi_amount} onChange={(e) => set({ emi_amount: money(e.target.value) })} />
              </FormField>
            )}
            {!running && (
              <FormField id="loan-disbursed" label="Money received on" optional>
                <Input id="loan-disbursed" type="date" value={f.disbursement_date} onChange={(e) => set({ disbursement_date: e.target.value })} />
              </FormField>
            )}
            <FormField id="loan-borrower" label="Whose loan" optional>
              <NativeSelect id="loan-borrower" value={f.borrower_person_id} onChange={(e) => set({ borrower_person_id: e.target.value })}>
                <option value="">Family</option>
                {(people.data ?? []).filter((x) => x.is_active).map((x) => (
                  <option key={x.id} value={x.id}>
                    {x.name}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField id="loan-method-pay" label="EMI paid from" optional>
              <NativeSelect id="loan-method-pay" value={f.payment_method_id} onChange={(e) => set({ payment_method_id: e.target.value })}>
                <option value="">Not set</option>
                {(methods.data ?? []).map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.label}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField id="loan-last4" label="Loan account, last 4 digits" optional error={fieldError("account_last4")}>
              <Input id="loan-last4" inputMode="numeric" maxLength={4} autoComplete="off" value={f.account_last4} onChange={(e) => set({ account_last4: e.target.value.replace(/\D/g, "") })} />
            </FormField>
          </FormGrid>
          {!running && (
            <Checkbox
              id="loan-record"
              checked={f.record_disbursement}
              onChange={(e) => set({ record_disbursement: e.target.checked })}
              label="Record the loan money as received (shown in cash flow, never counted as income)"
            />
          )}

          <section aria-live="polite" className="rounded-md border bg-muted/40 p-4">
            <h3 className="mb-2 text-sm font-semibold">Preview</h3>
            {!ready ? (
              <p className="text-sm text-muted-foreground">Fill in the amount, rate, months and EMI date to see the EMI.</p>
            ) : preview.isError ? (
              <InlineError error={preview.error} />
            ) : !p ? (
              <p className="text-sm text-muted-foreground">Calculating…</p>
            ) : (
              <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm sm:grid-cols-4">
                <div>
                  <dt className="text-muted-foreground">EMI</dt>
                  <dd className="font-heading text-lg font-semibold tabular-nums">{formatINR(p.emi_amount)}</dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Total interest</dt>
                  <dd className="font-semibold tabular-nums">{formatINR(p.total_interest, { whole: true })}</dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">EMIs</dt>
                  <dd className="font-semibold tabular-nums">{p.months}</dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Last EMI</dt>
                  <dd className="font-semibold">{shortDate(p.closure_date)}</dd>
                </div>
                {p.effective_rate && (
                  <p className="col-span-full text-xs text-muted-foreground">
                    A flat {rate(f.annual_rate)} costs about the same as {rate(p.effective_rate)} on a reducing-balance loan.
                  </p>
                )}
                {emiDiffers && (
                  <p className="col-span-full text-xs text-muted-foreground">
                    Using the bank&apos;s EMI. With it, the loan takes {p.months} EMIs.
                  </p>
                )}
              </dl>
            )}
          </section>
          <InlineError error={save.error instanceof ApiError && Object.keys(save.error.fields).length ? null : save.error} />
        </DialogBody>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onCancel}>
            Cancel
          </Button>
          <Button type="submit" disabled={save.isPending || !p}>
            {save.isPending ? "Saving…" : "Save loan"}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  );
}
