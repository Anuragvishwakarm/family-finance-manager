"use client";

/**
 * Plans & pricing: compare Free and Premium, and ask to upgrade.
 *
 * There is no online payment yet: the Admin sends a request, pays by UPI or
 * bank transfer, and Family Finance switches the plan on after checking the
 * payment. When online payment arrives, the same "Upgrade" button opens it.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CircleCheck, CircleMinus, Clock, Crown, Sparkles } from "lucide-react";
import { useState } from "react";

import { ConfirmDialog } from "@/components/confirm-dialog";
import { InlineError } from "@/components/error-text";
import { FormField, FormGrid } from "@/components/form-field";
import { PageHeader, Section } from "@/components/layout/page-header";
import { fieldErrorOf, generalError } from "@/components/money/project-forms";
import { Segmented } from "@/components/money/segmented";
import { CardSkeleton, ErrorState } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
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
import {
  subscriptionApi,
  type BillingPeriod,
  type HowToPay,
  type Plan,
  type PlanFeatureRow,
  type UpgradeRequest,
} from "@/lib/api";
import { formatDate, useHousehold } from "@/lib/household";
import { formatINR } from "@/lib/money";
import { cn } from "@/lib/utils";

const PERIODS = [
  { value: "MONTHLY", label: "Monthly" },
  { value: "YEARLY", label: "Yearly (save more)" },
] as const;

/** After any change, refresh everything about this household (plan, limits, requests). */
function usePlanMutation<R>(fn: () => Promise<R>, onDone?: () => void) {
  const { householdId } = useHousehold();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["household", householdId] });
      onDone?.();
    },
  });
}

function featureText(f: PlanFeatureRow) {
  if (f.kind === "switch") return f.label;
  if (f.limit === null) return `Unlimited ${f.label.toLowerCase()}`;
  if (f.unit === "MB") return `${f.label}: ${f.limit >= 1024 ? `${f.limit / 1024} GB` : `${f.limit} MB`}`;
  return `${f.label}: ${f.limit}`;
}

function priceOf(plan: Plan, period: BillingPeriod) {
  const v = period === "YEARLY" ? plan.price_yearly : plan.price_monthly;
  return v === null ? null : Number(v);
}

export default function PlansPage() {
  const { householdId, can } = useHousehold();
  const [period, setPeriod] = useState<BillingPeriod>("YEARLY");
  const [choosing, setChoosing] = useState<Plan | null>(null);
  const plans = useQuery({ queryKey: ["plans"], queryFn: () => subscriptionApi.plans() });
  const sub = useQuery({ queryKey: ["household", householdId, "subscription"], queryFn: () => subscriptionApi.get(householdId) });
  const ups = useQuery({ queryKey: ["household", householdId, "upgrades"], queryFn: () => subscriptionApi.upgrades(householdId) });
  const manage = can("subscription.manage");
  const pending = ups.data?.requests.find((r) => r.status === "PENDING");
  const lastDecided = ups.data?.requests.find((r) => r.status !== "PENDING");
  const currentCode = sub.data?.plan.code;

  return (
    <>
      <PageHeader
        title="Plans & pricing"
        description="Every family starts free. Upgrade when you need more members, more loans and projects, or unlimited exports. Nothing is ever deleted if you go back to Free."
        actions={<Segmented label="Billing period" value={period} onChange={setPeriod} options={PERIODS} />}
      />

      {pending && ups.data && <PendingCard req={pending} pay={ups.data.how_to_pay} manage={manage} />}
      {!pending && lastDecided?.status === "DECLINED" && (
        <Card className="border-warning/40 bg-warning-soft/40">
          <CardContent className="text-sm">
            <span className="font-semibold">Your last {lastDecided.plan_name} request was not approved.</span>{" "}
            {lastDecided.admin_note && <span>Reason: {lastDecided.admin_note}</span>}
          </CardContent>
        </Card>
      )}

      {plans.isPending || sub.isPending ? (
        <CardSkeleton className="h-96" />
      ) : plans.isError ? (
        <ErrorState error={plans.error} onRetry={() => plans.refetch()} />
      ) : (
        <div className="grid-auto-fit gap-4 [--min:18rem]">
          {plans.data.map((plan) => {
            const isCurrent = plan.code === currentCode;
            const price = priceOf(plan, period);
            const monthly = Number(plan.price_monthly ?? 0);
            const saving = period === "YEARLY" && price !== null && monthly ? monthly * 12 - price : 0;
            const paid = !plan.is_default;
            return (
              <Card key={plan.id} className={cn("flex flex-col", paid && "ring-2 ring-primary")}>
                <CardContent className="flex flex-1 flex-col gap-4">
                  <div className="flex flex-wrap items-center gap-2">
                    {paid ? <Crown className="size-5 text-primary" aria-hidden /> : <Sparkles className="size-5 text-muted-foreground" aria-hidden />}
                    <h2 className="font-heading text-xl font-semibold">{plan.name}</h2>
                    {isCurrent && <Badge variant="success">Your plan</Badge>}
                  </div>
                  <div>
                    {plan.is_default ? (
                      <p className="font-heading text-3xl font-semibold">₹0</p>
                    ) : price === null ? (
                      <p className="text-sm text-muted-foreground">Price coming soon</p>
                    ) : (
                      <p>
                        <span className="font-heading text-3xl font-semibold tabular-nums">{formatINR(price)}</span>
                        <span className="text-sm text-muted-foreground"> / {period === "YEARLY" ? "year" : "month"}</span>
                      </p>
                    )}
                    <p className="text-xs text-muted-foreground">
                      {plan.is_default
                        ? "Free for ever"
                        : saving > 0
                          ? `That's ${formatINR(price! / 12, { whole: true })} a month. You save ${formatINR(saving)}.`
                          : "Paid once a month."}
                    </p>
                  </div>
                  {plan.description && <p className="text-sm text-muted-foreground">{plan.description}</p>}
                  <ul className="flex flex-1 flex-col gap-2 text-sm" aria-label={`${plan.name} includes`}>
                    {plan.features.map((f) => {
                      const on = f.enabled;
                      return (
                        <li key={f.code} className={cn("flex items-start gap-2", !on && "text-muted-foreground")}>
                          {on ? (
                            <CircleCheck className="mt-0.5 size-4 shrink-0 text-success" aria-hidden />
                          ) : (
                            <CircleMinus className="mt-0.5 size-4 shrink-0" aria-hidden />
                          )}
                          <span>
                            {featureText(f)}
                            {!on && <span className="sr-only"> (not included)</span>}
                          </span>
                        </li>
                      );
                    })}
                  </ul>
                  {isCurrent ? (
                    <Button variant="outline" disabled>
                      {sub.data?.current_period_end ? `Active until ${formatDate(sub.data.current_period_end)}` : "Your current plan"}
                    </Button>
                  ) : plan.is_default ? (
                    <p className="text-center text-xs text-muted-foreground">You move back here when a paid plan ends.</p>
                  ) : !manage ? (
                    <p className="text-center text-sm text-muted-foreground">Ask your household Admin to upgrade.</p>
                  ) : (
                    <Button disabled={Boolean(pending) || price === null} onClick={() => setChoosing(plan)}>
                      {pending ? "Request already sent" : `Upgrade to ${plan.name}`}
                    </Button>
                  )}
                  {isCurrent && !plan.is_default && manage && !pending && (
                    <Button variant="ghost" onClick={() => setChoosing(plan)}>
                      Renew early
                    </Button>
                  )}
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}

      <Section title="Good to know">
        <Card>
          <CardContent>
            <dl className="grid gap-4 text-sm md:grid-cols-3">
              <div>
                <dt className="font-semibold">How do I pay?</dt>
                <dd className="text-muted-foreground">
                  Send the request, then pay by UPI or bank transfer using the details shown. Premium switches on as soon as the payment is checked. Card and UPI payment inside the app is coming.
                </dd>
              </div>
              <div>
                <dt className="font-semibold">What if I don&apos;t renew?</dt>
                <dd className="text-muted-foreground">
                  You go back to Free. Nothing is deleted: anything over a Free limit stays, you just can&apos;t add more of it.
                </dd>
              </div>
              <div>
                <dt className="font-semibold">Who pays?</dt>
                <dd className="text-muted-foreground">The plan belongs to the household. One payment covers every member.</dd>
              </div>
            </dl>
          </CardContent>
        </Card>
      </Section>

      <Dialog open={choosing !== null} onOpenChange={(o) => !o && setChoosing(null)}>
        {choosing && <UpgradeDialog plan={choosing} period={period} onDone={() => setChoosing(null)} />}
      </Dialog>
    </>
  );
}

function PayDetails({ pay, amount }: { pay: HowToPay; amount: string }) {
  const any = pay.upi_id || pay.bank_details;
  return any ? (
    <dl className="grid gap-x-6 gap-y-1 text-sm sm:grid-cols-[auto_1fr]">
      <dt className="text-muted-foreground">Amount</dt>
      <dd className="font-semibold tabular-nums">{formatINR(amount)}</dd>
      {pay.upi_id && (
        <>
          <dt className="text-muted-foreground">UPI ID</dt>
          <dd className="font-semibold break-all">{pay.upi_id}</dd>
        </>
      )}
      {pay.payee_name && (
        <>
          <dt className="text-muted-foreground">Name</dt>
          <dd>{pay.payee_name}</dd>
        </>
      )}
      {pay.bank_details && (
        <>
          <dt className="text-muted-foreground">Bank transfer</dt>
          <dd className="whitespace-pre-line">{pay.bank_details}</dd>
        </>
      )}
      <dt className="text-muted-foreground">Note to add</dt>
      <dd>Your household name</dd>
    </dl>
  ) : (
    <p className="text-sm text-muted-foreground">
      We&apos;ll contact you with payment details{pay.contact_email ? ` from ${pay.contact_email}` : ""}.
    </p>
  );
}

function PendingCard({ req, pay, manage }: { req: UpgradeRequest; pay: HowToPay; manage: boolean }) {
  const { householdId } = useHousehold();
  const cancel = usePlanMutation(() => subscriptionApi.cancelUpgrade(householdId, req.id));
  return (
    <Card className="border-info/30 bg-info-soft/50">
      <CardContent className="flex flex-col gap-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-start gap-3">
            <Clock className="mt-0.5 size-5 shrink-0 text-info" aria-hidden />
            <div>
              <p className="font-semibold">
                {req.plan_name} ({req.period_label.toLowerCase()}) is waiting for your payment
              </p>
              <p className="text-sm text-muted-foreground">
                Asked by {req.requested_by_name} on {formatDate(req.created_at.slice(0, 10))}. It switches on as soon as the payment is checked.
              </p>
            </div>
          </div>
          {manage && (
            <ConfirmDialog
              trigger={<Button variant="outline" size="sm">Cancel request</Button>}
              title="Cancel this upgrade request?"
              description="If you already paid, don't cancel: we'll switch the plan on after checking the payment."
              confirmLabel="Cancel request"
              isPending={cancel.isPending}
              error={cancel.error}
              onConfirm={() => cancel.mutate(undefined)}
            />
          )}
        </div>
        <div className="rounded-lg border bg-card p-4">
          <p className="mb-2 text-sm font-semibold">How to pay</p>
          <PayDetails pay={pay} amount={req.amount} />
        </div>
      </CardContent>
    </Card>
  );
}

function UpgradeDialog({ plan, period: initial, onDone }: { plan: Plan; period: BillingPeriod; onDone: () => void }) {
  const { householdId } = useHousehold();
  const [period, setPeriod] = useState<BillingPeriod>(initial);
  const [phone, setPhone] = useState("");
  const [note, setNote] = useState("");
  const price = priceOf(plan, period);
  const send = usePlanMutation(
    () => subscriptionApi.requestUpgrade(householdId, { plan_code: plan.code, billing_period: period, contact_phone: phone, note }),
    onDone,
  );
  const err = fieldErrorOf(send.error);
  return (
    <DialogContent>
      <form className="flex min-h-0 flex-1 flex-col" onSubmit={(e) => { e.preventDefault(); send.mutate(undefined); }}>
        <DialogHeader>
          <DialogTitle>Upgrade to {plan.name}</DialogTitle>
          <DialogDescription>Send the request, pay by UPI or bank transfer, and we switch {plan.name} on for your whole household.</DialogDescription>
        </DialogHeader>
        <DialogBody className="flex flex-col gap-4">
          <Segmented label="Billing period" value={period} onChange={setPeriod} options={PERIODS} />
          <p className="text-sm">
            You pay <span className="font-heading text-lg font-semibold tabular-nums">{price === null ? "–" : formatINR(price)}</span>{" "}
            for one {period === "YEARLY" ? "year" : "month"}.
          </p>
          <FormGrid>
            <FormField id="up-phone" label="Phone number" optional error={err("contact_phone")} hint="Only to reach you about the payment.">
              <Input id="up-phone" type="tel" inputMode="tel" autoComplete="tel" value={phone} onChange={(e) => setPhone(e.target.value)} />
            </FormField>
            <FormField id="up-note" label="Note" optional error={err("note")}>
              <Input id="up-note" maxLength={300} placeholder="Paying from Rahul's SBI account" value={note} onChange={(e) => setNote(e.target.value)} />
            </FormField>
          </FormGrid>
          <InlineError error={generalError(send.error)} />
        </DialogBody>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onDone}>
            Cancel
          </Button>
          <Button type="submit" disabled={send.isPending || price === null}>
            {send.isPending ? "Sending…" : "Send request"}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  );
}
