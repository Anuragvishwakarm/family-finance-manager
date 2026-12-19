"use client";

/** Household settings, reminder settings, and "leave household". */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BellRing, DoorOpen, Lock, Mail } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { ConfirmDialog } from "@/components/confirm-dialog";
import { InlineError } from "@/components/error-text";
import { PlanUsageCard, SupportAccessCard } from "@/components/plan-cards";
import { HouseholdDataCard } from "@/components/privacy-cards";
import { FormActions, FormField, FormGrid, FormSection } from "@/components/form-field";
import { PageHeader } from "@/components/layout/page-header";
import { CardSkeleton, ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { householdApi, preferenceApi, type Household, type HouseholdSettings, type NotificationPref } from "@/lib/api";
import { keys, MONTHS, useHousehold } from "@/lib/household";

export default function SettingsPage() {
  const { household, householdId, can } = useHousehold();
  const settings = useQuery({
    queryKey: keys.settings(householdId),
    queryFn: () => householdApi.settings(householdId),
  });
  const editable = can("household.manage") && household?.status === "ACTIVE";

  return (
    <>
      <PageHeader
        title="Settings"
        description="How this household works: its name, financial year, privacy and reminders, and which reminders you get."
        meta={
          !editable && (
            <span className="flex items-center gap-1.5">
              <Lock className="size-3.5" aria-hidden /> Only a Household Admin can change these.
            </span>
          )
        }
      />
      {household && settings.data ? (
        <SettingsForm household={household} settings={settings.data} editable={!!editable} />
      ) : settings.isError ? (
        <ErrorState error={settings.error} onRetry={() => settings.refetch()} />
      ) : (
        <div className="flex w-full max-w-6xl flex-col gap-(--section-gap)">
          <CardSkeleton className="h-56" />
          <CardSkeleton className="h-40" />
        </div>
      )}
      <PlanUsageCard />
      <SupportAccessCard />
      <MyNotificationsCard />
      <HouseholdDataCard />
      {!household?.support_until && <LeaveCard />}
    </>
  );
}

function SettingsForm({
  household,
  settings,
  editable,
}: {
  household: Household;
  settings: HouseholdSettings;
  editable: boolean;
}) {
  const { householdId } = useHousehold();
  const queryClient = useQueryClient();

  const [name, setName] = useState(household.name);
  const [fy, setFy] = useState(household.fy_start_month);
  const [visibility, setVisibility] = useState<Household["personal_visibility"]>(household.personal_visibility);
  const [reminderDays, setReminderDays] = useState(settings.reminder_days_before);
  const [thresholds, setThresholds] = useState(settings.budget_thresholds.join(", "));
  const [emailAmounts, setEmailAmounts] = useState(settings.email_amounts_enabled);

  const save = useMutation({
    mutationFn: async () => {
      await householdApi.update(householdId, {
        name,
        fy_start_month: fy,
        personal_visibility: visibility,
      });
      await householdApi.updateSettings(householdId, {
        reminder_days_before: reminderDays,
        budget_thresholds: thresholds
          .split(",")
          .map((t) => Number(t.trim()))
          .filter((n) => !Number.isNaN(n) && n > 0),
        email_amounts_enabled: emailAmounts,
      });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["household", householdId] });
      queryClient.invalidateQueries({ queryKey: ["households"] });
    },
  });

  return (
    <form
      className="w-full max-w-6xl"
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate();
      }}
    >
      <Card>
        <CardContent className="flex flex-col gap-6 divide-y *:pb-6 *:last:pb-0 sm:gap-8 sm:*:pb-8">
          <FormSection title="Household" description="The name everyone sees, and when your financial year begins.">
            <FormGrid>
              <FormField id="name" label="Household name">
                <Input id="name" required disabled={!editable} value={name} onChange={(e) => setName(e.target.value)} />
              </FormField>
              <FormField id="fy" label="Financial year starts in">
                <NativeSelect id="fy" disabled={!editable} value={fy} onChange={(e) => setFy(Number(e.target.value))}>
                  {MONTHS.map((m, i) => (
                    <option key={m} value={i + 1}>
                      {m}
                      {i === 3 ? " (Indian FY)" : ""}
                    </option>
                  ))}
                </NativeSelect>
              </FormField>
            </FormGrid>
          </FormSection>

          <FormSection title="Privacy" description="Personal entries are things like your own shopping or pocket money.">
            <FormField id="visibility" label="Who can see personal entries">
              <NativeSelect
                id="visibility"
                disabled={!editable}
                value={visibility}
                onChange={(e) => setVisibility(e.target.value as Household["personal_visibility"])}
              >
                <option value="CREATOR_AND_ADMINS">Only the person who added it, and Admins</option>
                <option value="ALL_MEMBERS">Everyone in the household</option>
              </NativeSelect>
            </FormField>
          </FormSection>

          <FormSection title="Reminders and alerts" description="When we remind you about bills and warn you about budgets.">
            <div className="flex flex-col gap-4">
              <FormGrid>
                <FormField id="days" label="Days before a due date to remind" hint="0 to 30 days">
                  <Input
                    id="days"
                    type="number"
                    inputMode="numeric"
                    min={0}
                    max={30}
                    disabled={!editable}
                    value={reminderDays}
                    onChange={(e) => setReminderDays(Number(e.target.value))}
                  />
                </FormField>
                <FormField id="thresholds" label="Budget alerts at (%)" hint="Separate with commas, e.g. 80, 100">
                  <Input
                    id="thresholds"
                    inputMode="decimal"
                    disabled={!editable}
                    value={thresholds}
                    onChange={(e) => setThresholds(e.target.value)}
                  />
                </FormField>
              </FormGrid>
              <label
                htmlFor="amounts"
                className="flex min-h-12 cursor-pointer items-center justify-between gap-4 rounded-md border bg-muted/40 px-3 py-2 text-sm sm:px-4"
              >
                <span>
                  <span className="block font-semibold">Show amounts in reminder emails</span>
                  <span className="block text-xs text-muted-foreground">Off unless you turn it on. Leave it off if others read your email.</span>
                </span>
                <Switch id="amounts" disabled={!editable} checked={emailAmounts} onCheckedChange={setEmailAmounts} />
              </label>
            </div>
          </FormSection>
        </CardContent>
        {editable && (
          <div className="flex flex-col gap-3 border-t bg-muted/40 px-4 py-3 sm:flex-row sm:items-center sm:justify-between sm:px-5">
            <div className="text-sm empty:hidden">
              <InlineError error={save.error} />
              {save.isSuccess && !save.isPending && <span className="font-medium text-success">Settings saved.</span>}
            </div>
            <FormActions className="pt-0">
              <Button type="submit" disabled={save.isPending}>
                {save.isPending ? "Saving…" : "Save settings"}
              </Button>
            </FormActions>
          </div>
        )}
      </Card>
    </form>
  );
}

/** Each person's own choice of reminders (design 2.15). Saved as soon as a switch moves. */
function MyNotificationsCard() {
  const { householdId } = useHousehold();
  const queryClient = useQueryClient();
  const key = ["household", householdId, "notification-preferences"];
  const prefs = useQuery({ queryKey: key, queryFn: () => preferenceApi.get(householdId) });
  const save = useMutation({
    mutationFn: (rows: NotificationPref[]) => preferenceApi.put(householdId, rows),
    onMutate: (rows) => queryClient.setQueryData(key, rows),
    onSuccess: (rows) => queryClient.setQueryData(key, rows),
    onError: () => queryClient.invalidateQueries({ queryKey: key }),
  });
  const change = (type: string, patch: Partial<NotificationPref>) =>
    save.mutate((prefs.data ?? []).map((p) => (p.type === type ? { ...p, ...patch } : p)));

  return (
    <Card className="w-full max-w-6xl">
      <CardContent>
        <FormSection
          title="My notifications"
          description="Only for you, in this household. Reminders arrive just after midnight (India time), a few days before something is due and again on the day. Invitations and security emails always arrive."
        >
          {prefs.isPending ? (
            <CardSkeleton className="h-40" />
          ) : prefs.isError ? (
            <ErrorState error={prefs.error} onRetry={() => prefs.refetch()} />
          ) : (
            <div className="flex flex-col gap-3">
              <ul className="divide-y rounded-md border" aria-label="Reminder choices">
                {prefs.data.map((p) => (
                  <li key={p.type} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-3 py-3 sm:px-4">
                    <div className="min-w-0 flex-1 basis-52">
                      <div className="text-sm font-semibold">{p.label}</div>
                      <div className="text-xs text-muted-foreground">{p.description}</div>
                    </div>
                    <div className="flex gap-4">
                      <label className="flex min-h-11 cursor-pointer items-center gap-2 text-xs font-medium text-muted-foreground">
                        <BellRing className="size-4" aria-hidden /> In app
                        <Switch
                          checked={p.in_app}
                          aria-label={`${p.label}: in the app`}
                          onCheckedChange={(v) => change(p.type, { in_app: v })}
                        />
                      </label>
                      <label className="flex min-h-11 cursor-pointer items-center gap-2 text-xs font-medium text-muted-foreground">
                        <Mail className="size-4" aria-hidden /> Email
                        <Switch
                          checked={p.email}
                          aria-label={`${p.label}: by email`}
                          onCheckedChange={(v) => change(p.type, { email: v })}
                        />
                      </label>
                    </div>
                  </li>
                ))}
              </ul>
              <InlineError error={save.error} />
            </div>
          )}
        </FormSection>
      </CardContent>
    </Card>
  );
}

function LeaveCard() {
  const { household, householdId } = useHousehold();
  const queryClient = useQueryClient();
  const router = useRouter();
  const leave = useMutation({
    mutationFn: () => householdApi.leave(householdId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["households"] });
      router.replace("/");
    },
  });

  return (
    <Card className="w-full max-w-6xl border-destructive/25">
      <CardContent>
        <FormSection
          title="Leave this household"
          description="You lose access straight away. If you are the only Admin, make someone else Admin first."
        >
          <div className="flex h-full items-center lg:justify-end">
            <ConfirmDialog
              trigger={
                <Button variant="destructive-outline" className="w-full sm:w-auto">
                  <DoorOpen aria-hidden /> Leave household
                </Button>
              }
              title={`Leave ${household?.name ?? "this household"}?`}
              description="You will lose access straight away. Someone will need to invite you again to come back."
              confirmLabel="Leave household"
              pendingLabel="Leaving…"
              isPending={leave.isPending}
              error={leave.error}
              onConfirm={() => leave.mutate()}
            />
          </div>
        </FormSection>
      </CardContent>
    </Card>
  );
}
