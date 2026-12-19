"use client";

/** "Create your household" (wireframe: Onboarding, step 3 of 3). */
import { zodResolver } from "@hookform/resolvers/zod";
import { useQueryClient } from "@tanstack/react-query";
import { Check } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";

import { FormAlert, FormField } from "@/components/form-field";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/select";
import { AuthShell } from "@/components/auth-shell";
import { householdApi } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { applyApiErrors } from "@/lib/form-errors";
import { householdSchema, type HouseholdInput } from "@/lib/schemas";

export default function OnboardingPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { user } = useAuth();
  const [formError, setFormError] = useState<string | null>(null);
  const form = useForm<HouseholdInput>({
    resolver: zodResolver(householdSchema),
    defaultValues: { name: "", timezone: "Asia/Kolkata", fy_start_month: 4 },
  });
  const { errors, isSubmitting } = form.formState;

  const onSubmit = form.handleSubmit(async (values) => {
    setFormError(null);
    try {
      const household = await householdApi.create(values);
      await queryClient.invalidateQueries({ queryKey: ["households"] });
      router.replace(`/${household.id}`);
    } catch (error) {
      setFormError(applyApiErrors(error, form.setError));
    }
  });

  if (user && !user.is_email_verified) {
    return (
      <AuthShell title="Verify your email first" subtitle="Open the link we emailed you, then come back here.">
        <Button asChild variant="outline" size="lg">
          <Link href={`/check-email?email=${encodeURIComponent(user.email)}`}>Resend the link</Link>
        </Button>
      </AuthShell>
    );
  }

  return (
    <AuthShell
      title="Create your household"
      subtitle="A private space for your family's money. Only people you invite can see it."
      icon={
        <div className="flex flex-col gap-3">
          <div className="flex gap-1.5" role="img" aria-label="Step 3 of 3">
            {[1, 2, 3].map((step) => (
              <span key={step} className="h-1.5 flex-1 rounded-full bg-primary" />
            ))}
          </div>
          <div className="flex items-center gap-2 text-sm font-semibold text-success">
            <Check className="size-4" aria-hidden /> Email verified
          </div>
        </div>
      }
    >
      <form onSubmit={onSubmit} className="flex flex-col gap-5" noValidate>
        <Card className="flex flex-col gap-4 p-5 sm:p-6">
          <FormAlert message={formError} />
          <FormField id="name" label="Household name" error={errors.name?.message}>
            <Input id="name" placeholder="Sharma Family" aria-invalid={!!errors.name} {...form.register("name")} />
          </FormField>
          <FormField id="timezone" label="Time zone" error={errors.timezone?.message}>
            <NativeSelect id="timezone" {...form.register("timezone")}>
              <option value="Asia/Kolkata">India (Asia/Kolkata)</option>
            </NativeSelect>
          </FormField>
          <FormField
            id="fy_start_month"
            label="Financial year starts in"
            hint="Used for yearly reports and budgets."
            error={errors.fy_start_month?.message}
          >
            <NativeSelect id="fy_start_month" {...form.register("fy_start_month", { valueAsNumber: true })}>
              <option value={4}>April (Indian FY)</option>
              <option value={1}>January</option>
            </NativeSelect>
          </FormField>
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-md bg-muted p-3 text-sm">
            <span className="text-muted-foreground">Currency</span>
            <span className="font-semibold">₹ Indian Rupee</span>
          </div>
        </Card>

        <Card className="flex flex-col gap-2 p-4">
          <div className="text-sm font-semibold">We&apos;ll set up for you</div>
          <ul className="list-disc pl-5 text-[13px] leading-relaxed text-muted-foreground">
            <li>Three roles: Household Admin (you), Family Member and Viewer</li>
            <li>Indian income and expense categories, and payment methods such as UPI, cash and cards</li>
          </ul>
        </Card>

        <Button type="submit" size="lg" disabled={isSubmitting}>
          {isSubmitting ? "Creating…" : "Create household"}
        </Button>
      </form>
    </AuthShell>
  );
}
