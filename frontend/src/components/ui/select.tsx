import * as React from "react";
import { ChevronDown } from "lucide-react";

import { fieldClass } from "@/components/ui/input";
import { cn } from "@/lib/utils";

/** A styled native <select>: accessible, and opens the phone's own picker on mobile. */
function NativeSelect({ className, ...props }: React.ComponentProps<"select">) {
  return (
    <div className="relative min-w-0">
      <select
        data-slot="select"
        className={cn(fieldClass, "cursor-pointer appearance-none truncate pr-10", className)}
        {...props}
      />
      <ChevronDown
        className="pointer-events-none absolute top-1/2 right-3 size-4 -translate-y-1/2 text-muted-foreground"
        aria-hidden
      />
    </div>
  );
}

export { NativeSelect };
