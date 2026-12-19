"use client";

import { useMutation } from "@tanstack/react-query";
import { CircleCheck, CircleX } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef } from "react";

import { AuthShell } from "@/components/auth-shell";
import { FullPageSpinner } from "@/components/states";
import { Button } from "@/components/ui/button";
import { ApiError, authApi } from "@/lib/api";
import { useAuth } from "@/lib/auth";

function VerifyEmail() {
  const token = useSearchParams().get("token") ?? "";
  const { user, setUser } = useAuth();
  const started = useRef(false);
  const verify = useMutation({
    mutationFn: () => authApi.verifyEmail(token),
    onSuccess: (verified) => {
      if (user && user.id === verified.id) setUser(verified);
    },
  });

  useEffect(() => {
    if (!started.current && token) {
      started.current = true;
      verify.mutate();
    }
  }, [token, verify]);

  if (!token || verify.isError) {
    const message =
      verify.error instanceof ApiError
        ? (Object.values(verify.error.fields).flat()[0] ?? verify.error.message)
        : "This link is not valid.";
    return (
      <AuthShell
        title="We couldn't verify your email"
        subtitle={String(message)}
        icon={<CircleX className="size-10 text-destructive" aria-hidden />}
      >
        <Button asChild variant="outline" size="lg">
          <Link href="/login">Go to log in</Link>
        </Button>
      </AuthShell>
    );
  }

  if (verify.isSuccess) {
    return (
      <AuthShell
        title="Email verified"
        subtitle="Thank you. Next, create your household."
        icon={<CircleCheck className="size-10 text-success" aria-hidden />}
      >
        <Button asChild size="lg">
          <Link href={user ? "/onboarding" : "/login"}>{user ? "Create household" : "Log in to continue"}</Link>
        </Button>
      </AuthShell>
    );
  }

  return <FullPageSpinner />;
}

export default function VerifyEmailPage() {
  return (
    <Suspense fallback={<FullPageSpinner />}>
      <VerifyEmail />
    </Suspense>
  );
}
