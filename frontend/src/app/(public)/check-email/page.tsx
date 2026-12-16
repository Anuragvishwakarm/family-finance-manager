"use client";

import { MailCheck } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";

import { AuthShell } from "@/components/auth-shell";
import { FullPageSpinner } from "@/components/full-page-spinner";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { authApi } from "@/lib/api";

function CheckEmail() {
  const email = useSearchParams().get("email") ?? "";
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);

  async function resend() {
    setBusy(true);
    await authApi.resendVerification(email).catch(() => undefined);
    setBusy(false);
    setSent(true);
  }

  return (
    <AuthShell
      title="Check your email"
      subtitle={
        <>
          We sent a verification link to <strong className="text-foreground">{email || "your email"}</strong>. Open it
          to finish setting up. The link works for 48 hours.
        </>
      }
    >
      <Card className="flex items-start gap-3 p-5 text-sm text-muted-foreground">
        <MailCheck className="mt-0.5 size-5 shrink-0 text-primary" aria-hidden />
        <p>Can&apos;t find it? Check your spam folder. In local development, every email lands in Mailpit at localhost:8025.</p>
      </Card>
      {email && (
        <Button variant="outline" onClick={resend} disabled={busy || sent}>
          {sent ? "Sent again" : busy ? "Sending…" : "Send the link again"}
        </Button>
      )}
      <p className="text-center text-sm text-muted-foreground">
        Already verified?{" "}
        <Link href="/login" className="font-semibold text-primary">
          Log in
        </Link>
      </p>
    </AuthShell>
  );
}

export default function CheckEmailPage() {
  return (
    <Suspense fallback={<FullPageSpinner />}>
      <CheckEmail />
    </Suspense>
  );
}
