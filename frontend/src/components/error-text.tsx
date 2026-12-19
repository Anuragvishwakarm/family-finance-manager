import { AlertCircle } from "lucide-react";

import { ApiError } from "@/lib/api";

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    const firstField = Object.values(error.fields).flat()[0];
    return firstField ? String(firstField) : error.message;
  }
  return "Could not reach the server. Please try again.";
}

export function InlineError({ error }: { error: unknown }) {
  if (!error) return null;
  return (
    <p role="alert" className="flex items-start gap-1.5 text-sm font-medium text-destructive">
      <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
      {errorMessage(error)}
    </p>
  );
}
