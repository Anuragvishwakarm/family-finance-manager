import { AlertTriangle, CheckCircle2, OctagonAlert } from "lucide-react";

import type { BudgetStatus } from "@/lib/api";
import { cn } from "@/lib/utils";

const LABEL: Record<BudgetStatus, string> = { OK: "On track", WARNING: "Close to limit", OVER: "Over budget" };

/** Status in words + icon, never colour alone. */
export function BudgetStatusText({ status, percent, className }: { status: BudgetStatus; percent?: number; className?: string }) {
  const Icon = status === "OVER" ? OctagonAlert : status === "WARNING" ? AlertTriangle : CheckCircle2;
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 text-xs font-semibold whitespace-nowrap",
        status === "OVER" && "text-destructive",
        status === "WARNING" && "text-warning",
        status === "OK" && "text-success",
        className,
      )}
    >
      <Icon className="size-3.5" aria-hidden />
      {status === "OVER" && percent !== undefined && percent <= 100 ? "Limit reached" : LABEL[status]}
    </span>
  );
}

/** A thin bar showing how much of a budget is used. Values over 100% fill the bar. */
export function BudgetMeter({ percent, status, label }: { percent: number; status: BudgetStatus; label: string }) {
  return (
    <div
      role="meter"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.min(percent, 100)}
      aria-valuetext={`${percent}% used`}
      className="h-2 w-full overflow-hidden rounded-full bg-muted"
    >
      <div
        className={cn(
          "h-full rounded-full transition-[width]",
          status === "OVER" && "bg-destructive",
          status === "WARNING" && "bg-warning",
          status === "OK" && "bg-primary",
        )}
        style={{ width: `${Math.min(percent, 100)}%` }}
      />
    </div>
  );
}
