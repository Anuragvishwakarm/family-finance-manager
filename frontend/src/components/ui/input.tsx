import * as React from "react";

import { cn } from "@/lib/utils";

/** Shared look for text inputs and selects. 16px text stops iPhones zooming in. */
export const fieldClass = cn(
  "h-11 w-full min-w-0 rounded-md border border-input bg-card px-3 text-base shadow-xs outline-none sm:text-[15px]",
  "transition-[border-color,box-shadow] placeholder:text-subtle-foreground hover:border-gray-400",
  "focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/25",
  "disabled:cursor-not-allowed disabled:bg-muted disabled:opacity-70",
  "aria-invalid:border-destructive aria-invalid:ring-destructive/20",
);

function Input({ className, type, ...props }: React.ComponentProps<"input">) {
  return <input type={type} data-slot="input" className={cn(fieldClass, className)} {...props} />;
}

export { Input };
