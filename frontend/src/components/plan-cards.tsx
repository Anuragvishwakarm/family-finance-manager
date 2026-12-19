"use client";

/**
 * Settings -> "Plan & usage" and "Support access" (design Part 12 and C1).
 *
 * Plan & usage: which plan the household is on and how much of each limit is used.
 * Support access: Family Finance staff can only look inside a household when its
 * Admin says yes here. Access is read-only, ends on its own, and every page they
 * open is written to the activity log.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, CircleCheck, CircleMinus, Crown, Eye, LifeBuoy, ShieldCheck, X } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { InlineError } from "@/components/error-text";
import { FormSection } from "@/components/form-field";
import { BudgetMeter } from "@/components/money/budget-meter";
import { CardSkeleton, ErrorState } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { NativeSelect } from "@/components/ui/select";
import { subscriptionApi, supportAccessApi, type PlanFeatureRow, type SupportGrant } from "@/lib/api";
import { formatDate, formatDateTime, useHousehold } from "@/lib/household";

const STATUS_TEXT = {
  ACTIVE: "Active",
  TRIALING: "Trial",
  PAST_DUE: "Payment due",
  CANCELLED: "Cancelled",
  EXPIRED: "Ended",
} as const;

function UsageRow({ f }: { f: PlanFeatureRow }) {
  if (f.kind === "switch") {
    return (
      <li className="flex items-center justify-between gap-3 py-2.5 text-sm">
        <span>{f.label}</span>
        {f.enabled ? (
          <span className="inline-flex items-center gap-1 text-xs font-semibold text-success">
            <CircleCheck className="size-4" aria-hidden /> Included
          </span>
        ) : (
          <span className="inline-flex items-center gap-1 text-xs font-semibold text-muted-foreground">
            <CircleMinus className="size-4" aria-hidden /> Not in this plan
          </span>
        )}
      </li>
    );
  }
  const used = f.used ?? 0;
  const unlimited = f.limit === null;
  const percent = unlimited || !f.limit ? 0 : Math.round((used / f.limit) * 100);
  const status = unlimited ? "OK" : used >= (f.limit ?? 0) ? "OVER" : percent >= 80 ? "WARNING" : "OK";
  // Storage has no counter yet (receipts arrive with attachments), so show only the allowance.
  const noCount = f.code === "storage.max_mb" || f.code === "households.max_per_user";
  return (
    <li className="flex flex-col gap-1.5 py-2.5">
      <div className="flex items-baseline justify-between gap-3 text-sm">
        <span>{f.label}</span>
        <span className="text-xs font-semibold whitespace-nowrap tabular-nums text-muted-foreground">
          {noCount
            ? unlimited
              ? "No limit"
              : `${f.limit}${f.unit === "MB" ? " MB" : ""}`
            : unlimited
              ? `${used} · no limit`
              : `${used} of ${f.limit}`}
        </span>
      </div>
      {!noCount && !unlimited && (
        <BudgetMeter percent={percent} status={status} label={`${f.label}: ${used} of ${f.limit} used`} />
      )}
    </li>
  );
}

export function PlanUsageCard() {
  const { householdId } = useHousehold();
  const sub = useQuery({
    queryKey: ["household", householdId, "subscription"],
    queryFn: () => subscriptionApi.get(householdId),
  });

  return (
    <Card id="plan" className="w-full max-w-6xl scroll-mt-24">
      <CardContent>
        <FormSection
          title="Plan & usage"
          description="What this household's plan allows, and how much is used right now. If a limit is reached, nothing is deleted: you just can't add more of that item."
        >
          {sub.isPending ? (
            <CardSkeleton className="h-48" />
          ) : sub.isError ? (
            <ErrorState error={sub.error} onRetry={() => sub.refetch()} />
          ) : (
            <div className="flex flex-col gap-3">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-heading text-lg font-semibold">{sub.data.plan.name} plan</span>
                <Badge variant={sub.data.status === "ACTIVE" ? "success" : "warning"}>
                  {STATUS_TEXT[sub.data.status]}
                </Badge>
                {sub.data.current_period_end && (
                  <span className="text-xs text-muted-foreground">
                    Renews or ends on {formatDate(sub.data.current_period_end)}
                  </span>
                )}
              </div>
              <div className="grid gap-x-8 md:grid-cols-2">
                <ul className="divide-y" aria-label="Limits">
                  {sub.data.features
                    .filter((f) => f.kind === "limit")
                    .map((f) => (
                      <UsageRow key={f.code} f={f} />
                    ))}
                </ul>
                <ul className="divide-y" aria-label="Features">
                  {sub.data.features
                    .filter((f) => f.kind === "switch")
                    .map((f) => (
                      <UsageRow key={f.code} f={f} />
                    ))}
                </ul>
              </div>
              <div className="flex flex-wrap items-center justify-between gap-3 border-t pt-3">
                <p className="text-sm text-muted-foreground">
                  {sub.data.plan.code === "free"
                    ? "Need more members, accounts or exports? Premium starts at ₹99 a month."
                    : "Thank you for supporting Family Finance."}
                </p>
                <Button asChild variant={sub.data.plan.code === "free" ? "default" : "outline"}>
                  <Link href={`/${householdId}/plans`}>
                    <Crown aria-hidden /> {sub.data.plan.code === "free" ? "See plans & upgrade" : "Plans & renewal"}
                  </Link>
                </Button>
              </div>
            </div>
          )}
        </FormSection>
      </CardContent>
    </Card>
  );
}

const GRANT_BADGE: Record<SupportGrant["status"], { text: string; variant: "info" | "success" | "muted" | "danger" }> = {
  REQUESTED: { text: "Waiting for you", variant: "info" },
  ACTIVE: { text: "Can look now", variant: "success" },
  REJECTED: { text: "Declined", variant: "muted" },
  REVOKED: { text: "Ended", variant: "muted" },
  EXPIRED: { text: "Ended", variant: "muted" },
};

export function SupportAccessCard() {
  const { householdId, household, can } = useHousehold();
  const queryClient = useQueryClient();
  const key = ["household", householdId, "support-access"];
  const allowed = can("support_access.grant") && !household?.support_until;
  const grants = useQuery({
    queryKey: key,
    queryFn: () => supportAccessApi.list(householdId),
    enabled: allowed,
  });
  if (!allowed) return null;

  return (
    <Card className="w-full max-w-6xl" id="support-access">
      <CardContent>
        <FormSection
          title="Support access"
          description="Family Finance staff cannot see your money. If you ask for help, they may request to look. You decide: access is read-only, ends by itself, and every page they open is listed in Activity."
        >
          {grants.isPending ? (
            <CardSkeleton className="h-24" />
          ) : grants.isError ? (
            <ErrorState error={grants.error} onRetry={() => grants.refetch()} />
          ) : grants.data.length === 0 ? (
            <div className="flex items-center gap-3 rounded-md border border-dashed p-4 text-sm text-muted-foreground">
              <ShieldCheck className="size-5 shrink-0 text-primary" aria-hidden />
              No requests. Nobody from Family Finance can look inside this household.
            </div>
          ) : (
            <ul className="divide-y rounded-md border" aria-label="Support requests">
              {grants.data.map((g) => (
                <GrantRow key={g.id} grant={g} onChange={() => queryClient.invalidateQueries({ queryKey: key })} />
              ))}
            </ul>
          )}
        </FormSection>
      </CardContent>
    </Card>
  );
}

function GrantRow({ grant, onChange }: { grant: SupportGrant; onChange: () => void }) {
  const { householdId } = useHousehold();
  const [hours, setHours] = useState(24);
  const act = useMutation({
    mutationFn: (action: "approve" | "reject" | "revoke") =>
      supportAccessApi.act(householdId, grant.id, action, action === "approve" ? hours : undefined),
    onSuccess: onChange,
  });
  const badge = GRANT_BADGE[grant.status];

  return (
    <li className="flex flex-col gap-3 px-3 py-3 sm:px-4">
      <div className="flex flex-wrap items-start gap-x-3 gap-y-1">
        <LifeBuoy className="mt-0.5 size-4 shrink-0 text-primary" aria-hidden />
        <div className="min-w-0 flex-1 basis-56">
          <div className="text-sm font-semibold">{grant.requested_by} from Family Finance support</div>
          <p className="text-sm break-words text-muted-foreground">&ldquo;{grant.reason}&rdquo;</p>
          <div className="mt-1 text-xs text-muted-foreground">
            Asked {formatDateTime(grant.created_at)}
            {grant.status === "ACTIVE" && grant.expires_at && <> · Access ends {formatDateTime(grant.expires_at)}</>}
            {grant.views > 0 && (
              <>
                {" "}
                · <Eye className="inline size-3.5 align-[-2px]" aria-hidden /> {grant.views} page
                {grant.views === 1 ? "" : "s"} viewed
              </>
            )}
          </div>
        </div>
        <Badge variant={badge.variant}>{badge.text}</Badge>
      </div>

      {grant.status === "REQUESTED" && (
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-end">
          <label className="flex items-center gap-2 text-sm text-muted-foreground">
            Allow for
            <NativeSelect
              value={hours}
              onChange={(e) => setHours(Number(e.target.value))}
              className="w-auto"
              aria-label="How long support may look"
            >
              <option value={4}>4 hours</option>
              <option value={24}>24 hours</option>
              <option value={48}>48 hours</option>
              <option value={72}>72 hours</option>
            </NativeSelect>
          </label>
          <Button variant="outline" size="sm" disabled={act.isPending} onClick={() => act.mutate("reject")}>
            <X aria-hidden /> Decline
          </Button>
          <Button size="sm" disabled={act.isPending} onClick={() => act.mutate("approve")}>
            <Check aria-hidden /> Allow read-only access
          </Button>
        </div>
      )}
      {grant.status === "ACTIVE" && (
        <div className="flex justify-end">
          <Button variant="destructive-outline" size="sm" disabled={act.isPending} onClick={() => act.mutate("revoke")}>
            <X aria-hidden /> End access now
          </Button>
        </div>
      )}
      <InlineError error={act.error} />
    </li>
  );
}
