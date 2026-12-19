"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { useForm } from "react-hook-form";

import { AuthShell } from "@/components/auth-shell";
import { FullPageSpinner } from "@/components/states";
import { FormAlert, FormField } from "@/components/form-field";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { safeNext } from "@/lib/pending-invite";
import { loginSchema, type LoginInput } from "@/lib/schemas";

function Login() {
  const router = useRouter();
  const params = useSearchParams();
  const next = safeNext(params.get("next"));
  const { login } = useAuth();
  const [formError, setFormError] = useState<string | null>(null);
  const form = useForm<LoginInput>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: params.get("email") ?? "", password: "" },
  });
  const { errors, isSubmitting } = form.formState;

  const onSubmit = form.handleSubmit(async ({ email, password }) => {
    setFormError(null);
    try {
      const user = await login(email, password);
      router.replace(
        user.is_email_verified ? (next ?? "/") : `/check-email?email=${encodeURIComponent(user.email)}`,
      );
    } catch (error) {
      setFormError(error instanceof ApiError ? error.message : "Could not reach the server.");
    }
  });

  return (
    <AuthShell title="Welcome back" subtitle="Log in to your family's money space.">
      <Card className="p-5 sm:p-6">
        <form onSubmit={onSubmit} className="flex flex-col gap-4" noValidate>
          <FormAlert message={formError} />
          {params.get("deleted") === "1" && (
            <p role="status" className="rounded-md border border-info/20 bg-info-soft p-3 text-sm text-info">
              Your account will be erased in 30 days. Changed your mind? Just log in again and the deletion is cancelled.
            </p>
          )}
          <FormField id="email" label="Email" error={errors.email?.message}>
            <Input id="email" type="email" autoComplete="email" aria-invalid={!!errors.email} {...form.register("email")} />
          </FormField>
          <FormField id="password" label="Password" error={errors.password?.message}>
            <Input
              id="password"
              type="password"
              autoComplete="current-password"
              aria-invalid={!!errors.password}
              {...form.register("password")}
            />
          </FormField>
          <Button type="submit" size="lg" disabled={isSubmitting}>
            {isSubmitting ? "Logging in…" : "Log in"}
          </Button>
        </form>
      </Card>
      <p className="text-center text-sm text-muted-foreground">
        New here?{" "}
        <Link href={`/register${next ? `?next=${encodeURIComponent(next)}` : ""}`} className="font-semibold text-primary">
          Create an account
        </Link>
      </p>
    </AuthShell>
  );
}

export default function LoginPage() {
  return (
    <Suspense fallback={<FullPageSpinner />}>
      <Login />
    </Suspense>
  );
}
