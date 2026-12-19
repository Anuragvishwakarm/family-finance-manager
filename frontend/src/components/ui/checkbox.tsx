import * as React from "react";

import { cn } from "@/lib/utils";

/** A native checkbox in the brand colour, with a label that is easy to tap. */
function Checkbox({ className, label, id, ...props }: React.ComponentProps<"input"> & { label: React.ReactNode }) {
  return (
    <label htmlFor={id} className={cn("flex min-h-11 cursor-pointer items-center gap-3 text-sm", className)}>
      <input id={id} type="checkbox" className="size-5 shrink-0 cursor-pointer rounded accent-primary" {...props} />
      <span>{label}</span>
    </label>
  );
}

export { Checkbox };
