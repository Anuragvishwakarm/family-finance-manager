import { Loader2 } from "lucide-react";

export function FullPageSpinner() {
  return (
    <div className="flex flex-1 items-center justify-center p-10" role="status" aria-live="polite">
      <Loader2 className="size-6 animate-spin text-primary" aria-hidden />
      <span className="sr-only">Loading</span>
    </div>
  );
}
