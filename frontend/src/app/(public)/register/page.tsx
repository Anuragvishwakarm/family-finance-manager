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
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { authApi } from "@/lib/api";
import { applyApiErrors } from "@/lib/form-errors";
import { registerSchema, type RegisterInput } from "@/lib/schemas";

function Register() {
  const router = useRouter();
  const params = useSearchParams();
  const [formError, setFormError] = useState<string | null>(null);
  const form = useForm<RegisterInput>({
    resolver: zodResolver(registerSchema),
    defaultValues: { full_name: "", email: params.get("email") ?? "", password: "", accept_privacy: false },
  });
  const { errors, isSubmitting } = form.formState;

  const onSubmit = form.handleSubmit(async (values) => {
    setFormError(null);
    try {
      const user = await authApi.register(values);
      router.push(`/check-email?email=${encodeURIComponent(user.email)}`);
    } catch (error) {
      setFormError(applyApiErrors(error, form.setError));
    }
  });

  return (
    <AuthShell
      title="Create your account"
      subtitle="Track your family's income, expenses, bills and loans in one private place."
    >
      <Card className="p-5 sm:p-6">
        <form onSubmit={onSubmit} className="flex flex-col gap-4" noValidate>
          <FormAlert message={formError} />
          <FormField id="full_name" label="Your name" error={errors.full_name?.message}>
            <Input id="full_name" autoComplete="name" aria-invalid={!!errors.full_name} {...form.register("full_name")} />
          </FormField>
          <FormField id="email" label="Email" error={errors.email?.message}>
            <Input id="email" type="email" autoComplete="email" aria-invalid={!!errors.email} {...form.register("email")} />
          </FormField>
          <FormField
            id="password"
            label="Password"
            hint="At least 10 characters. Avoid common passwords."
            error={errors.password?.message}
          >
            <Input
              id="password"
              type="password"
              autoComplete="new-password"
              aria-invalid={!!errors.password}
              {...form.register("password")}
            />
          </FormField>
          <div className="flex flex-col gap-1">
            <Checkbox
              id="accept_privacy"
              aria-invalid={!!errors.accept_privacy}
              label={
                <>
                  I have read the{" "}
                  <Link href="/privacy" target="_blank" className="font-semibold text-primary underline-offset-2 hover:underline">
                    privacy notice
                  </Link>{" "}
                  and agree that Family Finance stores my details to run my account.
                </>
              }
              {...form.register("accept_privacy")}
            />
            {errors.accept_privacy && (
              <span role="alert" className="text-xs font-medium text-destructive">
                {errors.accept_privacy.message}
              </span>
            )}
          </div>
          <Button type="submit" size="lg" disabled={isSubmitting}>
            {isSubmitting ? "Creating account…" : "Create account"}
          </Button>
        </form>
      </Card>
      <p className="text-center text-sm text-muted-foreground">
        Already have an account?{" "}
        <Link href={`/login${params.get("next") ? `?next=${encodeURIComponent(params.get("next")!)}` : ""}`} className="font-semibold text-primary">
          Log in
        </Link>
      </p>
    </AuthShell>
  );
}

export default function RegisterPage() {
  return (
    <Suspense fallback={<FullPageSpinner />}>
      <Register />
    </Suspense>
  );
}
