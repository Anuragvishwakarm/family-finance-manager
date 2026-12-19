import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";

import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs leading-5 font-semibold",
  {
    variants: {
      variant: {
        admin: "bg-foreground text-white",
        member: "bg-sky-100 text-sky-800",
        viewer: "bg-muted text-gray-700 ring-1 ring-border ring-inset",
        custom: "bg-secondary text-secondary-foreground",
        success: "bg-success-soft text-success ring-1 ring-success/20 ring-inset",
        warning: "bg-warning-soft text-warning ring-1 ring-warning/25 ring-inset",
        danger: "bg-destructive-soft text-destructive ring-1 ring-destructive/20 ring-inset",
        info: "bg-info-soft text-info ring-1 ring-info/20 ring-inset",
        muted: "bg-muted text-muted-foreground",
      },
    },
    defaultVariants: { variant: "custom" },
  },
);

function Badge({ className, variant, ...props }: React.ComponentProps<"span"> & VariantProps<typeof badgeVariants>) {
  return <span data-slot="badge" className={cn(badgeVariants({ variant }), className)} {...props} />;
}

function RoleBadge({ code, name }: { code: string; name: string }) {
  const variant = code === "admin" ? "admin" : code === "member" ? "member" : code === "viewer" ? "viewer" : "custom";
  return <Badge variant={variant}>{name}</Badge>;
}

export { Badge, RoleBadge, badgeVariants };
