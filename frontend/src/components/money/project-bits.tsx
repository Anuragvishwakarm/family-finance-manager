import {
  Armchair,
  Construction,
  Droplets,
  Hammer,
  Paintbrush,
  PlugZap,
  Wrench,
  Umbrella,
  type LucideIcon,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import type { CostLineType, ProjectStatus, ProjectType } from "@/lib/api";
import { cn } from "@/lib/utils";

export const PROJECT_TYPES: { value: ProjectType; label: string }[] = [
  { value: "WATERPROOFING", label: "Waterproofing" },
  { value: "PAINTING", label: "Painting" },
  { value: "PLUMBING", label: "Plumbing" },
  { value: "ELECTRICAL", label: "Electrical" },
  { value: "FURNITURE", label: "Furniture" },
  { value: "RENOVATION", label: "Renovation" },
  { value: "CONSTRUCTION", label: "Construction" },
  { value: "OTHER", label: "Other" },
];

export const LINE_TYPES: { value: CostLineType; label: string }[] = [
  { value: "MATERIAL", label: "Material" },
  { value: "LABOUR", label: "Labour" },
  { value: "OTHER", label: "Other" },
];

export const STATUSES: { value: ProjectStatus; label: string }[] = [
  { value: "PLANNED", label: "Planned" },
  { value: "IN_PROGRESS", label: "In progress" },
  { value: "ON_HOLD", label: "On hold" },
  { value: "COMPLETED", label: "Completed" },
  { value: "CANCELLED", label: "Cancelled" },
];

const ICONS: Record<ProjectType, LucideIcon> = {
  WATERPROOFING: Umbrella,
  PAINTING: Paintbrush,
  PLUMBING: Droplets,
  ELECTRICAL: PlugZap,
  FURNITURE: Armchair,
  RENOVATION: Hammer,
  CONSTRUCTION: Construction,
  OTHER: Wrench,
};

export function ProjectIcon({ type, className }: { type: ProjectType; className?: string }) {
  const Icon = ICONS[type] ?? Hammer;
  return (
    <span className={cn("flex size-10 shrink-0 items-center justify-center rounded-md bg-accent text-primary", className)} aria-hidden>
      <Icon className="size-5" />
    </span>
  );
}

export function ProjectStatusBadge({ status }: { status: ProjectStatus }) {
  const label = STATUSES.find((s) => s.value === status)?.label ?? status;
  const variant =
    status === "COMPLETED" ? "success" : status === "IN_PROGRESS" ? "info" : status === "ON_HOLD" ? "warning" : "muted";
  return <Badge variant={variant}>{label}</Badge>;
}

export const lineTypeLabel = (t: CostLineType) => LINE_TYPES.find((x) => x.value === t)?.label ?? t;

/** Spent against the estimate. Over the estimate turns the bar red and says so in words. */
export function SpentBar({ percent, over, label }: { percent: number | null; over: boolean; label: string }) {
  const p = percent ?? 0;
  return (
    <div
      role="meter"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.min(p, 100)}
      aria-valuetext={over ? `${p}% of the estimate, over budget` : `${p}% of the estimate spent`}
      className="h-2 w-full overflow-hidden rounded-full bg-muted"
    >
      <div
        className={cn("h-full rounded-full transition-[width]", over ? "bg-destructive" : p >= 90 ? "bg-warning" : "bg-primary")}
        style={{ width: `${Math.min(p, 100)}%` }}
      />
    </div>
  );
}
