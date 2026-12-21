"use client";

import { MailCheck } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";

import { AuthShell } from "@/components/auth-shell";
import { FullPageSpinner } from "@/components/states";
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
      icon={
        <span className="flex size-12 items-center justify-center rounded-full bg-accent text-primary">
          <MailCheck className="size-6" aria-hidden />
        </span>
      }
      title="Check your email"
      subtitle={
        <>
          We sent a verification link to <strong className="text-foreground">{email || "your email"}</strong>. Open it
          to finish setting up. The link works for 48 hours.
        </>
      }
    >
      <Card className="p-4 text-sm leading-relaxed text-muted-foreground sm:p-5">
        <p>
          Can&apos;t find it? Wait a minute, then check your spam or promotions folder.
          {process.env.NODE_ENV !== "production" && " In local development, every email lands in Mailpit at localhost:8025."}
        </p>
      </Card>
      {email && (
        <Button variant="outline" size="lg" onClick={resend} disabled={busy || sent}>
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
