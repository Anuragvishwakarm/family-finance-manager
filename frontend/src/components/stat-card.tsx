import Link from "next/link";

import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

/** A summary number for the dashboard. Place several inside a `grid-auto-fit`. */
export function StatCard({
  label,
  value,
  hint,
  icon: Icon,
  href,
  loading,
  tone = "default",
}: {
  label: string;
  value: React.ReactNode;
  hint?: React.ReactNode;
  icon: React.ComponentType<{ className?: string }>;
  href?: string;
  loading?: boolean;
  tone?: "default" | "success" | "warning" | "info";
}) {
  const body = (
    <>
      <div className="flex items-start justify-between gap-3">
        <span className="text-sm font-medium text-muted-foreground">{label}</span>
        <span
          className={cn(
            "hidden size-9 shrink-0 items-center justify-center rounded-md @[10.5rem]/stat:flex",
            tone === "default" && "bg-accent text-primary",
            tone === "success" && "bg-success-soft text-success",
            tone === "warning" && "bg-warning-soft text-warning",
            tone === "info" && "bg-info-soft text-info",
          )}
        >
          <Icon className="size-[18px]" aria-hidden />
        </span>
      </div>
      {loading ? (
        <Skeleton className="mt-1 h-8 w-16" />
      ) : (
        <div className="font-heading text-stat font-bold tabular-nums">{value}</div>
      )}
      {hint && <div className="text-xs text-muted-foreground">{hint}</div>}
    </>
  );
  const className =
    "@container/stat flex min-w-0 flex-col gap-2 rounded-lg border bg-card p-4 shadow-card sm:p-5 transition-[box-shadow,border-color]";
  return href ? (
    <Link href={href} className={cn(className, "hover:border-primary/40 hover:shadow-raised focus-visible:ring-[3px] focus-visible:ring-ring/40 focus-visible:outline-none")}>
      {body}
    </Link>
  ) : (
    <div className={className}>{body}</div>
  );
}
