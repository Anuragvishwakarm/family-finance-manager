import type { FieldValues, Path, UseFormSetError } from "react-hook-form";

import { ApiError } from "@/lib/api";

/** Show the API's field errors under the matching form inputs. Returns a page-level message. */
export function applyApiErrors<T extends FieldValues>(error: unknown, setError: UseFormSetError<T>) {
  if (!(error instanceof ApiError)) return "Could not reach the server. Please try again.";
  for (const [field, messages] of Object.entries(error.fields)) {
    if (field === "non_field_errors") continue;
    const message = Array.isArray(messages) ? messages.join(" ") : String(messages);
    setError(field as Path<T>, { type: "server", message });
  }
  return Object.keys(error.fields).length ? null : error.message;
}
