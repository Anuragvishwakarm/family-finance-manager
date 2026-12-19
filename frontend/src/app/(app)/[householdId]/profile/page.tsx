"use client";

/**
 * My profile: your name and phone, and changing your password. Uses the
 * existing /me and /me/change-password endpoints.
 */
import { useMutation } from "@tanstack/react-query";
import { KeyRound, Mail } from "lucide-react";
import { useState } from "react";

import { InlineError } from "@/components/error-text";
import { FormActions, FormField, FormGrid } from "@/components/form-field";
import { PageHeader } from "@/components/layout/page-header";
import { MyDataCard } from "@/components/privacy-cards";
import { Avatar } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { authApi, type User } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate } from "@/lib/household";

export default function ProfilePage() {
  const { user } = useAuth();
  if (!user) return null;
  return (
    <>
      <PageHeader title="My profile" description="Your own details. These are the same in every household you belong to." />
      <Card className="w-full max-w-6xl">
        <CardContent className="flex flex-col items-center gap-4 text-center sm:flex-row sm:text-left">
          <Avatar name={user.full_name} size="xl" />
          <div className="min-w-0 flex-1">
            <div className="truncate font-heading text-xl font-bold">{user.full_name}</div>
            <div className="mt-0.5 flex items-center justify-center gap-1.5 text-sm text-muted-foreground sm:justify-start">
              <Mail className="size-4 shrink-0" aria-hidden />
              <span className="truncate">{user.email}</span>
            </div>
          </div>
          <div className="flex flex-wrap justify-center gap-2">
            {user.is_email_verified && <Badge variant="success">Email verified</Badge>}
            <Badge variant="muted">Member since {formatDate(user.date_joined)}</Badge>
          </div>
        </CardContent>
      </Card>
      <div className="grid-auto-fit w-full max-w-6xl items-start gap-(--section-gap) [--min:24rem]">
        <DetailsCard key={user.id} user={user} />
        <PasswordCard />
      </div>
      <MyDataCard />
    </>
  );
}

function DetailsCard({ user }: { user: User }) {
  const { setUser } = useAuth();
  const [fullName, setFullName] = useState(user.full_name);
  const [phone, setPhone] = useState(user.phone);
  const save = useMutation({
    mutationFn: () => authApi.updateMe({ full_name: fullName, phone }),
    onSuccess: setUser,
  });
  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>Personal details</CardTitle>
          <CardDescription>Shown to members of your households.</CardDescription>
        </div>
      </CardHeader>
      <CardContent>
        <form
          className="flex flex-col gap-4"
          onSubmit={(e) => {
            e.preventDefault();
            save.mutate();
          }}
        >
          <FormGrid>
            <FormField id="full_name" label="Full name">
              <Input id="full_name" required autoComplete="name" value={fullName} onChange={(e) => setFullName(e.target.value)} />
            </FormField>
            <FormField id="phone" label="Phone" optional>
              <Input
                id="phone"
                type="tel"
                inputMode="tel"
                autoComplete="tel"
                placeholder="+91 98765 43210"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
              />
            </FormField>
            <FormField id="email" label="Email" hint="Your login email can't be changed here." className="col-span-full">
              <Input id="email" value={user.email} disabled readOnly />
            </FormField>
          </FormGrid>
          <InlineError error={save.error} />
          {save.isSuccess && !save.isPending && <p className="text-sm font-medium text-success">Details saved.</p>}
          <FormActions>
            <Button type="submit" disabled={save.isPending}>
              {save.isPending ? "Saving…" : "Save details"}
            </Button>
          </FormActions>
        </form>
      </CardContent>
    </Card>
  );
}

function PasswordCard() {
  const { setUser } = useAuth();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const change = useMutation({
    mutationFn: () => authApi.changePassword({ current_password: current, new_password: next }),
    onSuccess: (session) => {
      setUser(session.user);
      setCurrent("");
      setNext("");
    },
  });
  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>Change password</CardTitle>
          <CardDescription>You stay logged in here. Every other device is logged out.</CardDescription>
        </div>
      </CardHeader>
      <CardContent>
        <form
          className="flex flex-col gap-4"
          onSubmit={(e) => {
            e.preventDefault();
            change.mutate();
          }}
        >
          <FormGrid>
            <FormField id="current_password" label="Current password">
              <Input
                id="current_password"
                type="password"
                required
                autoComplete="current-password"
                value={current}
                onChange={(e) => setCurrent(e.target.value)}
              />
            </FormField>
            <FormField id="new_password" label="New password" hint="At least 10 characters. Avoid common passwords.">
              <Input
                id="new_password"
                type="password"
                required
                minLength={10}
                autoComplete="new-password"
                value={next}
                onChange={(e) => setNext(e.target.value)}
              />
            </FormField>
          </FormGrid>
          <InlineError error={change.error} />
          {change.isSuccess && !change.isPending && (
            <p className="text-sm font-medium text-success">Password changed. Other devices have been logged out.</p>
          )}
          <FormActions>
            <Button type="submit" variant="outline" disabled={change.isPending}>
              <KeyRound aria-hidden /> {change.isPending ? "Changing…" : "Change password"}
            </Button>
          </FormActions>
        </form>
      </CardContent>
    </Card>
  );
}
