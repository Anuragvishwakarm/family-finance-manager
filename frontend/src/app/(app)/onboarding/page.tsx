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
import { householdApi } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { applyApiErrors } from "@/lib/form-errors";
import { householdSchema, type HouseholdInput } from "@/lib/schemas";

const selectClass =
  "h-11 w-full rounded-md border border-input bg-card px-3 text-base outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/30";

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
      <main className="mx-auto flex w-full max-w-md flex-1 flex-col gap-4 px-5 py-10">
        <h1 className="text-2xl font-bold">Verify your email first</h1>
        <p className="text-muted-foreground">Open the link we emailed you, then come back here.</p>
        <Button asChild variant="outline">
          <Link href={`/check-email?email=${encodeURIComponent(user.email)}`}>Resend the link</Link>
        </Button>
      </main>
    );
  }

  return (
    <main className="mx-auto flex w-full max-w-md flex-1 flex-col gap-5 px-5 py-8">
      <div className="flex gap-1.5" aria-label="Step 3 of 3">
        {[1, 2, 3].map((step) => (
          <span key={step} className="h-1.5 flex-1 rounded-full bg-primary" />
        ))}
      </div>
      <div className="flex items-center gap-2 text-sm font-semibold text-success">
        <Check className="size-4" aria-hidden /> Email verified
      </div>
      <div>
        <h1 className="text-[28px] font-bold leading-tight">Create your household</h1>
        <p className="mt-2 text-[15px] leading-relaxed text-muted-foreground">
          A private space for your family&apos;s money. Only people you invite can see it.
        </p>
      </div>

      <form onSubmit={onSubmit} className="flex flex-col gap-5" noValidate>
        <Card className="flex flex-col gap-4 p-5">
          <FormAlert message={formError} />
          <FormField id="name" label="Household name" error={errors.name?.message}>
            <Input id="name" placeholder="Sharma Family" aria-invalid={!!errors.name} {...form.register("name")} />
          </FormField>
          <FormField id="timezone" label="Time zone" error={errors.timezone?.message}>
            <select id="timezone" className={selectClass} {...form.register("timezone")}>
              <option value="Asia/Kolkata">India (Asia/Kolkata)</option>
            </select>
          </FormField>
          <FormField
            id="fy_start_month"
            label="Financial year starts in"
            hint="Used for yearly reports and budgets."
            error={errors.fy_start_month?.message}
          >
            <select
              id="fy_start_month"
              className={selectClass}
              {...form.register("fy_start_month", { valueAsNumber: true })}
            >
              <option value={4}>April (Indian FY)</option>
              <option value={1}>January</option>
            </select>
          </FormField>
          <div className="flex items-center justify-between rounded-md bg-muted p-3 text-sm">
            <span className="text-muted-foreground">Currency</span>
            <span className="font-semibold">₹ Indian Rupee</span>
          </div>
        </Card>

        <Card className="flex flex-col gap-2 p-4">
          <div className="text-sm font-semibold">We&apos;ll set up for you</div>
          <ul className="text-[13px] leading-relaxed text-muted-foreground">
            <li>Three roles: Household Admin (you), Family Member and Viewer</li>
            <li>Indian expense categories and payment methods (coming in the next phase)</li>
          </ul>
        </Card>

        <Button type="submit" size="lg" disabled={isSubmitting}>
          {isSubmitting ? "Creating…" : "Create household"}
        </Button>
      </form>
    </main>
  );
}
