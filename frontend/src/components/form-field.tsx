import { AlertCircle } from "lucide-react";

import { Label } from "@/components/ui/label";
import { cn } from "@/lib/utils";

/** A label, an input and its hint or error message, wired up for screen readers. */
export function FormField({
  id,
  label,
  error,
  hint,
  optional,
  className,
  children,
}: {
  id: string;
  label: string;
  error?: string;
  hint?: React.ReactNode;
  optional?: boolean;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <div className={cn("flex min-w-0 flex-col gap-1.5", className)}>
      <Label htmlFor={id}>
        {label}
        {optional && <span className="ml-1 font-normal text-subtle-foreground">(optional)</span>}
      </Label>
      {children}
      {hint && !error && <span className="text-xs leading-relaxed text-muted-foreground">{hint}</span>}
      {error && (
        <span id={`${id}-error`} role="alert" className="flex items-start gap-1 text-xs font-medium text-destructive">
          <AlertCircle className="mt-px size-3.5 shrink-0" aria-hidden />
          {error}
        </span>
      )}
    </div>
  );
}

/**
 * Lays out form fields: one column on phones, then as many columns as fit
 * (each at least ~15rem). Give a field `className="col-span-full"` to make it
 * take the whole row.
 */
export function FormGrid({ className, children }: { className?: string; children: React.ReactNode }) {
  return <div className={cn("grid-auto-fit gap-x-4 gap-y-4 [--min:15rem]", className)}>{children}</div>;
}

/** Save / Cancel row. Buttons are full width on phones, right-aligned on larger screens. */
export function FormActions({ className, children }: { className?: string; children: React.ReactNode }) {
  return (
    <div className={cn("flex flex-col-reverse gap-2 pt-1 sm:flex-row sm:justify-end", className)}>{children}</div>
  );
}

export function FormAlert({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <div
      role="alert"
      className="flex items-start gap-2 rounded-md border border-destructive/30 bg-destructive-soft p-3 text-sm text-destructive"
    >
      <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
      {message}
    </div>
  );
}

/**
 * A titled block of a settings-style form. On wide screens the title and
 * explanation sit on the left and the fields on the right; on narrow screens
 * the title goes on top.
 */
export function FormSection({
  title,
  description,
  children,
  className,
}: {
  title: string;
  description?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <section
      className={cn(
        "grid min-w-0 gap-x-8 gap-y-3 lg:grid-cols-[minmax(12rem,18rem)_minmax(0,1fr)] 2xl:grid-cols-[minmax(12rem,22rem)_minmax(0,1fr)]",
        className,
      )}
    >
      <div className="min-w-0">
        <h2 className="font-heading text-base font-semibold">{title}</h2>
        {description && <p className="mt-1 text-sm leading-relaxed text-muted-foreground">{description}</p>}
      </div>
      <div className="min-w-0">{children}</div>
    </section>
  );
}
