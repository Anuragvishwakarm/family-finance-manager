"use client";

/**
 * Repeating payments (design 2.14): set up a rule, and confirm what fell due.
 * A rule never creates money on its own. Only "Confirm" adds the real entry.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { InlineError } from "@/components/error-text";
import { FormField, FormGrid } from "@/components/form-field";
import { Segmented } from "@/components/money/segmented";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { DialogBody, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/select";
import {
  ApiError,
  householdApi,
  moneyApi,
  recurringApi,
  type Frequency,
  type Kind,
  type RecurringRule,
  type RuleInput,
  type UpcomingItem,
} from "@/lib/api";
import { keys, MONTHS, useHousehold } from "@/lib/household";
import { categoryTree, formatINR, moneyKeys, shortDate, todayISO } from "@/lib/money";

export const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const UNIT: Record<Frequency, [string, string]> = {
  DAILY: ["day", "days"],
  WEEKLY: ["week", "weeks"],
  MONTHLY: ["month", "months"],
  YEARLY: ["year", "years"],
};

export function RuleStatusBadge({ status }: { status: RecurringRule["status"] }) {
  if (status === "ACTIVE") return <Badge variant="success">Active</Badge>;
  if (status === "PAUSED") return <Badge variant="warning">Paused</Badge>;
  return <Badge variant="muted">Ended</Badge>;
}

function weekdayOf(iso: string) {
  const [y, m, d] = iso.split("-").map(Number);
  return (new Date(Date.UTC(y, m - 1, d)).getUTCDay() + 6) % 7; // Monday = 0
}

export function RuleDialog({ rule, onDone }: { rule: RecurringRule | null; onDone: () => void }) {
  const { householdId, household, can } = useHousehold();
  const qc = useQueryClient();
  const today = todayISO(household?.timezone);
  const canIncome = can("income.view");
  const canExpense = can("expense.view");

  const [f, setF] = useState(() => ({
    target_type: (rule?.target_type ?? (canExpense ? "EXPENSE" : "INCOME")) as Kind,
    description: rule?.description ?? "",
    amount: rule ? String(Number(rule.amount)) : "",
    amount_varies: rule?.amount_varies ?? false,
    category_id: rule?.category?.id ?? "",
    payment_method_id: rule?.payment_method?.id ?? "",
    paid_by_person_id: rule?.paid_by_person?.id ?? "",
    frequency: (rule?.frequency ?? "MONTHLY") as Frequency,
    interval: rule?.interval ?? 1,
    by_weekday: rule?.by_weekday ?? weekdayOf(rule?.start_date ?? today),
    by_month_day: rule?.by_month_day ?? Number((rule?.start_date ?? today).slice(8, 10)),
    by_month: rule?.by_month ?? Number((rule?.start_date ?? today).slice(5, 7)),
    start_date: rule?.start_date ?? today,
    end_date: rule?.end_date ?? "",
    remind_days_before: rule?.remind_days_before == null ? "" : String(rule.remind_days_before),
  }));
  const set = (patch: Partial<typeof f>) => setF((v) => ({ ...v, ...patch }));

  const categories = useQuery({
    queryKey: [...moneyKeys.categories(householdId), f.target_type],
    queryFn: () => moneyApi.categories(householdId, { kind: f.target_type }),
  });
  const methods = useQuery({ queryKey: moneyKeys.methods(householdId), queryFn: () => moneyApi.paymentMethods(householdId) });
  const people = useQuery({ queryKey: keys.people(householdId), queryFn: () => householdApi.people(householdId) });
  const tree = categoryTree(categories.data ?? []);

  const save = useMutation({
    mutationFn: () => {
      const body: RuleInput = {
        description: f.description.trim(),
        amount: f.amount,
        amount_varies: f.amount_varies,
        category_id: f.category_id,
        payment_method_id: f.payment_method_id || null,
        paid_by_person_id: f.paid_by_person_id || null,
        frequency: f.frequency,
        interval: f.interval,
        by_weekday: f.frequency === "WEEKLY" ? f.by_weekday : null,
        by_month_day: f.frequency === "MONTHLY" || f.frequency === "YEARLY" ? f.by_month_day : null,
        by_month: f.frequency === "YEARLY" ? f.by_month : null,
        start_date: f.start_date,
        end_date: f.end_date || null,
        remind_days_before: f.remind_days_before === "" ? null : Number(f.remind_days_before),
      };
      return rule
        ? recurringApi.update(householdId, rule.id, { ...body, version: rule.version })
        : recurringApi.create(householdId, { ...body, target_type: f.target_type });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: moneyKeys.rules(householdId) });
      qc.invalidateQueries({ queryKey: moneyKeys.upcoming(householdId) });
      onDone();
    },
  });
  const err = (name: string) => (save.error instanceof ApiError ? save.error.fields[name]?.[0] : undefined);
  const otherError = save.error instanceof ApiError && Object.keys(save.error.fields).length ? null : save.error;
  const unit = UNIT[f.frequency];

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
          <DialogTitle>{rule ? "Change repeating payment" : "New repeating payment"}</DialogTitle>
          <DialogDescription>
            For things that come round again, like rent, the maid&apos;s salary or your salary. We remind you when each one is due. Nothing is
            counted until you confirm it.
          </DialogDescription>
        </DialogHeader>
        <DialogBody className="flex flex-col gap-5">
          {!rule && canExpense && canIncome && (
            <Segmented
              label="Type"
              value={f.target_type}
              onChange={(v) => set({ target_type: v, category_id: "" })}
              options={[
                { value: "EXPENSE", label: "Money going out" },
                { value: "INCOME", label: "Money coming in" },
              ]}
            />
          )}
          <FormGrid>
            <FormField id="r-desc" label="What is it?" error={err("description")}>
              <Input
                id="r-desc"
                required
                maxLength={200}
                placeholder={f.target_type === "INCOME" ? "Salary" : "Maid salary"}
                value={f.description}
                onChange={(e) => set({ description: e.target.value })}
              />
            </FormField>
            <FormField
              id="r-amount"
              label="Amount (₹)"
              error={err("amount")}
              hint={f.amount_varies ? "Usual amount. You can change it each time." : undefined}
            >
              <Input
                id="r-amount"
                required
                inputMode="decimal"
                placeholder="0"
                className="tabular-nums"
                value={f.amount}
                onChange={(e) => set({ amount: e.target.value.replace(/[^\d.]/g, "") })}
              />
            </FormField>
            <FormField id="r-cat" label="Category" error={err("category_id")}>
              <NativeSelect id="r-cat" required value={f.category_id} onChange={(e) => set({ category_id: e.target.value })}>
                <option value="" disabled>
                  {categories.isPending ? "Loading…" : "Choose a category"}
                </option>
                {tree.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField id="r-method" label={f.target_type === "INCOME" ? "Received in" : "Paid with"} optional>
              <NativeSelect id="r-method" value={f.payment_method_id} onChange={(e) => set({ payment_method_id: e.target.value })}>
                <option value="">Not set</option>
                {(methods.data ?? [])
                  .filter((m) => m.is_active || m.id === f.payment_method_id)
                  .map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.label}
                    </option>
                  ))}
              </NativeSelect>
            </FormField>
            <FormField id="r-person" label={f.target_type === "INCOME" ? "Received by" : "Paid by"} optional>
              <NativeSelect id="r-person" value={f.paid_by_person_id} onChange={(e) => set({ paid_by_person_id: e.target.value })}>
                <option value="">Not set</option>
                {(people.data ?? [])
                  .filter((p) => p.is_active || p.id === f.paid_by_person_id)
                  .map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
              </NativeSelect>
            </FormField>
          </FormGrid>
          <Checkbox
            id="r-varies"
            checked={f.amount_varies}
            onChange={(e) => set({ amount_varies: e.target.checked })}
            label={
              <>
                <span className="font-medium">The amount changes each time</span>
                <span className="block text-xs text-muted-foreground">
                  Like electricity or a phone bill: we ask you for the amount when you confirm.
                </span>
              </>
            }
          />

          <fieldset className="flex flex-col gap-4 rounded-lg border p-4">
            <legend className="px-1 text-sm font-semibold">When does it repeat?</legend>
            <FormGrid className="[--min:11rem]">
              <FormField id="r-freq" label="Repeats" error={err("frequency")}>
                <NativeSelect id="r-freq" value={f.frequency} onChange={(e) => set({ frequency: e.target.value as Frequency })}>
                  <option value="DAILY">Daily</option>
                  <option value="WEEKLY">Weekly</option>
                  <option value="MONTHLY">Monthly</option>
                  <option value="YEARLY">Yearly</option>
                </NativeSelect>
              </FormField>
              <FormField id="r-int" label="Every" error={err("interval")} hint={`1 = every ${unit[0]}, 2 = every other ${unit[0]}`}>
                <div className="flex items-center gap-2">
                  <Input
                    id="r-int"
                    type="number"
                    min={1}
                    max={36}
                    inputMode="numeric"
                    className="w-20"
                    value={f.interval}
                    onChange={(e) => set({ interval: Math.max(1, Number(e.target.value) || 1) })}
                  />
                  <span className="text-sm text-muted-foreground">{f.interval === 1 ? unit[0] : unit[1]}</span>
                </div>
              </FormField>
              {f.frequency === "WEEKLY" && (
                <FormField id="r-wd" label="On">
                  <NativeSelect id="r-wd" value={f.by_weekday} onChange={(e) => set({ by_weekday: Number(e.target.value) })}>
                    {WEEKDAYS.map((d, i) => (
                      <option key={d} value={i}>
                        {d}
                      </option>
                    ))}
                  </NativeSelect>
                </FormField>
              )}
              {f.frequency === "YEARLY" && (
                <FormField id="r-month" label="Month">
                  <NativeSelect id="r-month" value={f.by_month} onChange={(e) => set({ by_month: Number(e.target.value) })}>
                    {MONTHS.map((m, i) => (
                      <option key={m} value={i + 1}>
                        {m}
                      </option>
                    ))}
                  </NativeSelect>
                </FormField>
              )}
              {(f.frequency === "MONTHLY" || f.frequency === "YEARLY") && (
                <FormField id="r-day" label="Day of the month" hint={f.by_month_day > 28 ? "Shorter months use their last day." : undefined}>
                  <NativeSelect id="r-day" value={f.by_month_day} onChange={(e) => set({ by_month_day: Number(e.target.value) })}>
                    {Array.from({ length: 31 }, (_, i) => i + 1).map((d) => (
                      <option key={d} value={d}>
                        {d}
                      </option>
                    ))}
                  </NativeSelect>
                </FormField>
              )}
              <FormField id="r-start" label="Starts" error={err("start_date")}>
                <Input id="r-start" type="date" required value={f.start_date} onChange={(e) => set({ start_date: e.target.value })} />
              </FormField>
              <FormField id="r-end" label="Ends" optional error={err("end_date")}>
                <Input id="r-end" type="date" min={f.start_date} value={f.end_date} onChange={(e) => set({ end_date: e.target.value })} />
              </FormField>
              <FormField
                id="r-remind"
                label="Remind me (days before)"
                optional
                hint="Leave empty to use the household setting."
                error={err("remind_days_before")}
              >
                <Input
                  id="r-remind"
                  type="number"
                  min={0}
                  max={30}
                  inputMode="numeric"
                  value={f.remind_days_before}
                  onChange={(e) => set({ remind_days_before: e.target.value })}
                />
              </FormField>
            </FormGrid>
          </fieldset>
          <InlineError error={otherError} />
        </DialogBody>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onDone}>
            Cancel
          </Button>
          <Button type="submit" disabled={save.isPending}>
            {save.isPending ? "Saving…" : rule ? "Save changes" : "Set it up"}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  );
}

export function ConfirmItemDialog({ item, onDone }: { item: UpcomingItem; onDone: () => void }) {
  const { householdId, household } = useHousehold();
  const qc = useQueryClient();
  const today = todayISO(household?.timezone);
  const [amount, setAmount] = useState(String(Number(item.expected_amount)));
  // Paid early or late? Default to the due date if it has passed, else today.
  const [date, setDate] = useState(item.due_date < today ? item.due_date : today);
  const confirm = useMutation({
    mutationFn: () => recurringApi.confirm(householdId, item.id, { amount, txn_date: date }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: moneyKeys.all(householdId) });
      onDone();
    },
  });
  const err = (name: string) => (confirm.error instanceof ApiError ? confirm.error.fields[name]?.[0] : undefined);
  const incoming = item.target_type === "INCOME";

  return (
    <DialogContent size="sm">
      <form
        className="flex min-h-0 flex-1 flex-col"
        onSubmit={(e) => {
          e.preventDefault();
          confirm.mutate();
        }}
      >
        <DialogHeader>
          <DialogTitle>{incoming ? "Confirm money received" : "Confirm payment"}</DialogTitle>
          <DialogDescription>
            {item.description}, due {shortDate(item.due_date)}. This adds it to your {incoming ? "income" : "expenses"}.
          </DialogDescription>
        </DialogHeader>
        <DialogBody className="flex flex-col gap-4">
          <FormField
            id="c-amount"
            label="Amount (₹)"
            error={err("amount")}
            hint={item.amount_varies ? "This one changes each time: check the amount." : `Usually ${formatINR(item.expected_amount)}.`}
          >
            <Input
              id="c-amount"
              required
              autoFocus={item.amount_varies}
              inputMode="decimal"
              className="font-heading text-lg font-semibold tabular-nums"
              value={amount}
              onChange={(e) => setAmount(e.target.value.replace(/[^\d.]/g, ""))}
            />
          </FormField>
          <FormField id="c-date" label={incoming ? "Received on" : "Paid on"} error={err("txn_date")}>
            <Input id="c-date" type="date" required value={date} onChange={(e) => setDate(e.target.value)} />
          </FormField>
          <InlineError error={confirm.error instanceof ApiError && Object.keys(confirm.error.fields).length ? null : confirm.error} />
        </DialogBody>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onDone}>
            Cancel
          </Button>
          <Button type="submit" disabled={confirm.isPending}>
            {confirm.isPending ? "Saving…" : "Confirm"}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  );
}
