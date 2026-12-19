import { Bike, Car, Gem, GraduationCap, House, Landmark, Tv, Wallet, type LucideIcon } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import type { Loan, LoanInstallment, LoanType } from "@/lib/api";
import { cn } from "@/lib/utils";

export const LOAN_TYPES: { value: LoanType; label: string }[] = [
  { value: "HOME", label: "Home loan" },
  { value: "CAR", label: "Car loan" },
  { value: "BIKE", label: "Two-wheeler loan" },
  { value: "PERSONAL", label: "Personal loan" },
  { value: "EDUCATION", label: "Education loan" },
  { value: "CONSUMER", label: "Consumer durable loan" },
  { value: "GOLD", label: "Gold loan" },
  { value: "OTHER", label: "Other loan" },
];

const ICONS: Record<LoanType, LucideIcon> = {
  HOME: House,
  CAR: Car,
  BIKE: Bike,
  PERSONAL: Wallet,
  EDUCATION: GraduationCap,
  CONSUMER: Tv,
  GOLD: Gem,
  OTHER: Landmark,
};

export function LoanIcon({ type, className }: { type: LoanType; className?: string }) {
  const Icon = ICONS[type] ?? Landmark;
  return (
    <span className={cn("flex size-10 shrink-0 items-center justify-center rounded-md bg-accent text-primary", className)} aria-hidden>
      <Icon className="size-5" />
    </span>
  );
}

export function LoanStatusBadge({ loan }: { loan: Loan }) {
  if (loan.status === "CLOSED") return <Badge variant="success">Repaid</Badge>;
  if (loan.status === "FORECLOSED") return <Badge variant="success">Closed early</Badge>;
  return <Badge variant="info">Active</Badge>;
}

export function InstallmentBadge({ row, today }: { row: LoanInstallment; today: string }) {
  if (row.status === "PAID") return <Badge variant="success">Paid</Badge>;
  if (row.status === "SUPERSEDED") return <Badge variant="muted">Replaced</Badge>;
  if (row.due_date < today) return <Badge variant="danger">Overdue</Badge>;
  if (row.status === "PARTIALLY_PAID") return <Badge variant="warning">Part paid</Badge>;
  return <Badge variant="muted">Upcoming</Badge>;
}

/** "8.75%" without trailing zeros. */
export function rate(value: string) {
  return `${Number(value)}%`;
}

/** "15 years 4 months" from a number of months. */
export function months(n: number) {
  const y = Math.floor(n / 12);
  const m = n % 12;
  const parts = [y && `${y} year${y > 1 ? "s" : ""}`, m && `${m} month${m > 1 ? "s" : ""}`].filter(Boolean);
  return parts.join(" ") || "0 months";
}

/** A thin bar for "how much of the loan is repaid" (one hue: it is progress, not status). */
export function RepaidBar({ percent, label }: { percent: number; label: string }) {
  return (
    <div
      role="meter"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={percent}
      aria-valuetext={`${percent}% repaid`}
      className="h-2 w-full overflow-hidden rounded-full bg-muted"
    >
      <div className="h-full rounded-full bg-primary" style={{ width: `${Math.min(percent, 100)}%` }} />
    </div>
  );
}
