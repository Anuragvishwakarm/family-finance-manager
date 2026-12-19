"use client";

import { SearchX, TriangleAlert } from "lucide-react";
import Link from "next/link";

import { AuthShell } from "@/components/auth-shell";
import { AppShell } from "@/components/layout/app-shell";
import { FullPageSpinner } from "@/components/states";
import { Button } from "@/components/ui/button";
import { ApiError } from "@/lib/api";
import { useHousehold } from "@/lib/household";

export default function HouseholdLayout({ children }: { children: React.ReactNode }) {
  const { household, query } = useHousehold();

  if (query.isPending) return <FullPageSpinner />;

  if (query.isError || !household) {
    const notFound = query.error instanceof ApiError && query.error.status === 404;
    return (
      <AuthShell
        icon={
          notFound ? (
            <SearchX className="size-10 text-muted-foreground" aria-hidden />
          ) : (
            <TriangleAlert className="size-10 text-destructive" aria-hidden />
          )
        }
        title={notFound ? "Household not found" : "Something went wrong"}
        subtitle={notFound ? "It does not exist, or you are not a member of it." : query.error?.message}
      >
        <Button asChild variant="outline" size="lg">
          <Link href="/">Go to my households</Link>
        </Button>
      </AuthShell>
    );
  }

  return <AppShell household={household}>{children}</AppShell>;
}
