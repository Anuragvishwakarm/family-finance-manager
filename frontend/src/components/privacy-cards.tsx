"use client";

/**
 * Your rights under India's DPDP Act 2023, as buttons:
 *   Settings (Household Admin): download everything, delete the household.
 *   Profile (everyone): download my data, delete my account.
 * Deleting always gives 30 days to change your mind.
 */
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Download, Trash2, Undo2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { InlineError } from "@/components/error-text";
import { FormField, FormSection } from "@/components/form-field";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  Dialog,
  DialogBody,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { privacyApi } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate, useHousehold } from "@/lib/household";

export function HouseholdDataCard() {
  const { household, householdId, can } = useHousehold();
  const queryClient = useQueryClient();
  const exportAll = useMutation({ mutationFn: () => privacyApi.exportHousehold(householdId) });
  const cancel = useMutation({
    mutationFn: () => privacyApi.cancelDeletion(householdId),
    onSuccess: (h) => queryClient.setQueryData(["household", householdId], h),
  });
  if (!household || !can("household.manage") || household.support_until) return null;
  const pending = household.status === "DELETION_PENDING";

  return (
    <Card className="w-full max-w-6xl border-destructive/25" id="household-data">
      <CardContent>
        <FormSection
          title="Your household's data"
          description={
            <>
              Download a full copy (a ZIP with a JSON file and spreadsheets), or delete the household.
              See the <Link href="/privacy" className="font-semibold text-primary">privacy notice</Link>.
            </>
          }
        >
          <div className="flex flex-col gap-4">
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <p className="text-sm text-muted-foreground">Everything: entries, bills, loans, projects, family support, members and the activity log.</p>
              <Button variant="outline" onClick={() => exportAll.mutate()} disabled={exportAll.isPending} className="shrink-0">
                <Download aria-hidden /> {exportAll.isPending ? "Preparing…" : "Download all data"}
              </Button>
            </div>
            <InlineError error={exportAll.error} />
            <div className="border-t pt-4">
              {pending ? (
                <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                  <p className="text-sm font-medium text-destructive">
                    This household will be erased on{" "}
                    {household.deletion_scheduled_for && formatDate(household.deletion_scheduled_for)}.
                  </p>
                  <Button onClick={() => cancel.mutate()} disabled={cancel.isPending} className="shrink-0">
                    <Undo2 aria-hidden /> {cancel.isPending ? "Cancelling…" : "Cancel deletion"}
                  </Button>
                </div>
              ) : (
                <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                  <p className="text-sm text-muted-foreground">
                    Deleting makes the household read-only at once and erases it after 30 days. Every member is told.
                  </p>
                  <DeleteHouseholdDialog />
                </div>
              )}
              <InlineError error={cancel.error} />
            </div>
          </div>
        </FormSection>
      </CardContent>
    </Card>
  );
}

function DeleteHouseholdDialog() {
  const { household, householdId } = useHousehold();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [typed, setTyped] = useState("");
  const del = useMutation({
    mutationFn: () => privacyApi.requestDeletion(householdId, typed),
    onSuccess: (h) => {
      queryClient.setQueryData(["household", householdId], h);
      setOpen(false);
    },
  });
  const matches = typed.trim().toLowerCase() === household?.name.trim().toLowerCase();
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button variant="destructive-outline" className="shrink-0">
          <Trash2 aria-hidden /> Delete household
        </Button>
      </DialogTrigger>
      <DialogContent size="sm">
        <form
          className="contents"
          onSubmit={(e) => {
            e.preventDefault();
            del.mutate();
          }}
        >
          <DialogHeader>
            <DialogTitle>Delete {household?.name}?</DialogTitle>
            <DialogDescription>
              It becomes read-only now and is erased for good after 30 days, with every entry, bill, loan and
              project. An Admin can cancel until then. Download a copy first if you want to keep it.
            </DialogDescription>
          </DialogHeader>
          <DialogBody className="flex flex-col gap-3">
            <FormField id="confirm-name" label={`Type “${household?.name}” to confirm`}>
              <Input id="confirm-name" value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="off" />
            </FormField>
            <InlineError error={del.error} />
          </DialogBody>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setOpen(false)}>
              Keep it
            </Button>
            <Button type="submit" variant="destructive" disabled={!matches || del.isPending}>
              {del.isPending ? "Deleting…" : "Delete household"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

export function MyDataCard() {
  const router = useRouter();
  const { logout } = useAuth();
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState("");
  const exportMe = useMutation({ mutationFn: privacyApi.exportMe });
  const del = useMutation({
    mutationFn: () => privacyApi.deleteAccount(password),
    onSuccess: async () => {
      await logout().catch(() => undefined);
      router.replace("/login?deleted=1");
    },
  });

  return (
    <Card className="w-full max-w-6xl border-destructive/25">
      <CardContent>
        <FormSection
          title="Your data and account"
          description={
            <>
              Your rights under India&apos;s data protection law. Read the{" "}
              <Link href="/privacy" className="font-semibold text-primary">privacy notice</Link>.
            </>
          }
        >
          <div className="flex flex-col gap-4">
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <p className="text-sm text-muted-foreground">Your account details and which households you belong to.</p>
              <Button variant="outline" className="shrink-0" onClick={() => exportMe.mutate()} disabled={exportMe.isPending}>
                <Download aria-hidden /> Download my data
              </Button>
            </div>
            <InlineError error={exportMe.error} />
            <div className="flex flex-col gap-2 border-t pt-4 sm:flex-row sm:items-center sm:justify-between">
              <p className="text-sm text-muted-foreground">
                You are logged out everywhere and your account is erased after 30 days. Log in before then to cancel.
              </p>
              <Dialog open={open} onOpenChange={setOpen}>
                <DialogTrigger asChild>
                  <Button variant="destructive-outline" className="shrink-0">
                    <Trash2 aria-hidden /> Delete my account
                  </Button>
                </DialogTrigger>
                <DialogContent size="sm">
                  <form
                    className="contents"
                    onSubmit={(e) => {
                      e.preventDefault();
                      del.mutate();
                    }}
                  >
                    <DialogHeader>
                      <DialogTitle>Delete your account?</DialogTitle>
                      <DialogDescription>
                        If you are the only person in a household, that household is deleted too. If you are the only
                        Admin of a household with other people, make someone else Admin first.
                      </DialogDescription>
                    </DialogHeader>
                    <DialogBody className="flex flex-col gap-3">
                      <FormField id="delete-password" label="Your password">
                        <Input
                          id="delete-password"
                          type="password"
                          autoComplete="current-password"
                          value={password}
                          onChange={(e) => setPassword(e.target.value)}
                        />
                      </FormField>
                      <InlineError error={del.error} />
                    </DialogBody>
                    <DialogFooter>
                      <Button type="button" variant="outline" onClick={() => setOpen(false)}>
                        Keep my account
                      </Button>
                      <Button type="submit" variant="destructive" disabled={!password || del.isPending}>
                        {del.isPending ? "Deleting…" : "Delete my account"}
                      </Button>
                    </DialogFooter>
                  </form>
                </DialogContent>
              </Dialog>
            </div>
          </div>
        </FormSection>
      </CardContent>
    </Card>
  );
}
