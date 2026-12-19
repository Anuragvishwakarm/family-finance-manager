"use client";

import * as React from "react";
import { Tooltip as T } from "radix-ui";

import { cn } from "@/lib/utils";

const TooltipProvider = T.Provider;

/** A small label on hover or keyboard focus. Used for icon-only buttons. */
function Tooltip({
  content,
  side = "right",
  disabled,
  children,
}: {
  content: React.ReactNode;
  side?: "top" | "right" | "bottom" | "left";
  disabled?: boolean;
  children: React.ReactElement;
}) {
  if (disabled) return children;
  return (
    <T.Root>
      <T.Trigger asChild>{children}</T.Trigger>
      <T.Portal>
        <T.Content
          side={side}
          sideOffset={8}
          className={cn(
            "z-50 rounded-md bg-foreground px-2.5 py-1.5 text-xs font-medium text-white shadow-raised",
            "data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=delayed-open]:animate-in data-[state=delayed-open]:fade-in-0",
          )}
        >
          {content}
        </T.Content>
      </T.Portal>
    </T.Root>
  );
}

export { Tooltip, TooltipProvider };
