"use client";

/**
 * Household home. For now it proves the plumbing works end to end: it loads
 * the household and its members through the tenant-scoped API. The full
 * dashboard (wireframe: Main) arrives with the income and expense phases.
 */
import { useQuery } from "@tanstack/react-query";
import { LogOut, Users } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";

import { FullPageSpinner } from "@/components/full-page-spinner";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ApiError, householdApi } from "@/lib/api";
import { useAuth } from "@/lib/auth";

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
  "September", "October", "November", "December"];

export default function HouseholdHome() {
  const { householdId } = useParams<{ householdId: string }>();
  const router = useRouter();
  const { user, logout } = useAuth();
  const household = useQuery({ queryKey: ["household", householdId], queryFn: () => householdApi.get(householdId) });
  const canSeeMembers = household.data?.my_permissions.includes("member.view") ?? false;
  const members = useQuery({
    queryKey: ["household", householdId, "members"],
    queryFn: () => householdApi.members(householdId),
    enabled: canSeeMembers,
  });

  if (household.isPending) return <FullPageSpinner />;

  if (household.isError) {
    const notFound = household.error instanceof ApiError && household.error.status === 404;
    return (
      <main className="mx-auto flex w-full max-w-md flex-1 flex-col gap-4 px-5 py-10">
        <h1 className="text-2xl font-bold">{notFound ? "Household not found" : "Something went wrong"}</h1>
        <p className="text-muted-foreground">
          {notFound ? "It does not exist, or you are not a member of it." : household.error.message}
        </p>
        <Button asChild variant="outline">
          <Link href="/">Go to my households</Link>
        </Button>
      </main>
    );
  }

  const h = household.data;
  return (
    <div className="mx-auto flex w-full max-w-3xl flex-1 flex-col">
      <header className="flex items-center justify-between px-5 pt-5 pb-3">
        <div className="flex items-center gap-2">
          <span className="flex size-9 items-center justify-center rounded-md bg-secondary font-bold text-secondary-foreground">
            {h.name.charAt(0).toUpperCase()}
          </span>
          <span>
            <span className="block text-xs text-muted-foreground">Household</span>
            <span className="block font-semibold">{h.name}</span>
          </span>
        </div>
        <Button
          variant="outline"
          size="icon"
          aria-label="Log out"
          onClick={async () => {
            await logout();
            router.replace("/login");
          }}
        >
          <LogOut className="size-5" aria-hidden />
        </Button>
      </header>

      <main className="flex flex-col gap-4 px-4 pb-10">
        <Card className="border-primary bg-primary p-5 text-primary-foreground">
          <div className="text-sm opacity-90">Welcome, {user?.full_name.split(" ")[0]}</div>
          <div className="mt-1 font-heading text-2xl font-bold">Your household is ready</div>
          <p className="mt-2 text-sm opacity-90">
            You are the {h.my_role?.name}. Income, expenses and your dashboard come next.
          </p>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Settings</CardTitle>
          </CardHeader>
          <CardContent className="grid grid-cols-2 gap-3 text-sm">
            <div className="text-muted-foreground">Currency</div>
            <div className="font-semibold">₹ {h.currency}</div>
            <div className="text-muted-foreground">Time zone</div>
            <div className="font-semibold">{h.timezone}</div>
            <div className="text-muted-foreground">Financial year starts</div>
            <div className="font-semibold">{MONTHS[h.fy_start_month - 1]}</div>
          </CardContent>
        </Card>

        {canSeeMembers && (
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Users className="size-4" aria-hidden /> Members
              </CardTitle>
              <CardDescription>Inviting family members arrives in the next phase.</CardDescription>
            </CardHeader>
            <CardContent>
              <ul className="flex flex-col gap-3">
                {members.data?.results.map((m) => (
                  <li key={m.id} className="flex items-center justify-between gap-3 text-sm">
                    <span>
                      <span className="block font-semibold">{m.full_name}</span>
                      <span className="block text-muted-foreground">{m.email}</span>
                    </span>
                    <span className="rounded-full bg-secondary px-2.5 py-1 text-xs font-semibold text-secondary-foreground">
                      {m.role.name}
                    </span>
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>
        )}
      </main>
    </div>
  );
}
