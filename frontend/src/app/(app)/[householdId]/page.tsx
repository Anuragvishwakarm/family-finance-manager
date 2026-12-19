"use client";

/**
 * Household dashboard: money overview, budget and bills for this month, setup
 * steps, members and recent activity. Each widget shows only with its permission.
 */
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  Circle,
  CircleCheck,
  HeartHandshake,
  History,
  MailOpen,
  ShieldCheck,
  UserPlus,
  Users,
} from "lucide-react";
import Link from "next/link";

import { activityLabel } from "@/components/activity-labels";
import { PageHeader } from "@/components/layout/page-header";
import { MoneyOverview, recentQuery } from "@/components/money/money-overview";
import { BillsCard, BudgetCard, LoansCard, ProjectsCard, SupportCard, UpcomingCard } from "@/components/money/plan-cards";
import { StatCard } from "@/components/stat-card";
import { EmptyState, ErrorState, ListSkeleton } from "@/components/states";
import { Avatar } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { householdApi, loanApi } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDateTime, keys, MONTHS, useHousehold } from "@/lib/household";
import { moneyKeys } from "@/lib/money";

export default function HouseholdHome() {
  const { user } = useAuth();
  const { household, householdId, can } = useHousehold();
  const base = `/${householdId}`;

  const members = useQuery({
    queryKey: keys.members(householdId),
    queryFn: () => householdApi.members(householdId),
    enabled: can("member.view"),
  });
  const people = useQuery({ queryKey: keys.people(householdId), queryFn: () => householdApi.people(householdId) });
  const invitations = useQuery({
    queryKey: keys.invitations(householdId),
    queryFn: () => householdApi.invitations(householdId),
    enabled: can("member.invite"),
  });
  const roles = useQuery({
    queryKey: keys.roles(householdId),
    queryFn: () => householdApi.roles(householdId),
    enabled: can("member.permissions"),
  });
  const recent = useQuery({ ...recentQuery(householdId), enabled: can("dashboard.view") });
  const loanCount = useQuery({
    queryKey: moneyKeys.loanSummary(householdId),
    queryFn: () => loanApi.summary(householdId),
    enabled: can("loan.view"),
  });
  const activity = useQuery({
    queryKey: keys.audit(householdId, 1),
    queryFn: () => householdApi.auditLogs(householdId, 1),
    enabled: can("audit.view"),
  });
  if (!household) return null;

  const pendingInvites = invitations.data?.results.filter((i) => i.status === "PENDING").length ?? 0;
  const activePeople = people.data?.filter((p) => p.is_active).length ?? 0;

  const steps = [
    { done: true, label: "Create your household" },
    {
      done: (recent.data?.count ?? 0) > 0,
      label: "Add your first expense or income",
      href: "/expenses",
      show: can("expense.add"),
    },
    {
      done: (loanCount.data?.active_count ?? 0) + (loanCount.data?.closed_count ?? 0) > 0,
      label: "Add your loans, if any",
      href: "/loans",
      show: can("loan.manage"),
    },
    {
      done: (people.data?.length ?? 0) > 0,
      label: "Add family people (parents, children without a login)",
      href: "/people",
      show: can("people.manage"),
    },
    {
      done: (members.data?.count ?? 0) > 1,
      label: "Invite a family member",
      href: "/members",
      show: can("member.invite"),
    },
  ].filter((s) => s.show !== false);
  const doneCount = steps.filter((s) => s.done).length;

  const stats = [
    can("member.view") && {
      label: "Members",
      value: members.data?.count ?? 0,
      hint: invitations.data ? `${invitations.data.places_used} of ${invitations.data.member_limit} places used` : "People with a login",
      icon: Users,
      href: `${base}/members`,
      loading: members.isPending,
    },
    {
      label: "Family people",
      value: activePeople,
      hint: "Relatives without a login",
      icon: HeartHandshake,
      href: `${base}/people`,
      loading: people.isPending,
      tone: "info" as const,
    },
    can("member.invite") && {
      label: "Pending invitations",
      value: pendingInvites,
      hint: pendingInvites ? "Waiting for them to join" : "None waiting",
      icon: MailOpen,
      href: `${base}/members`,
      loading: invitations.isPending,
      tone: "warning" as const,
    },
    can("member.permissions") && {
      label: "Roles",
      value: roles.data?.length ?? 0,
      hint: `${roles.data?.filter((r) => !r.is_system).length ?? 0} custom`,
      icon: ShieldCheck,
      href: `${base}/roles`,
      loading: roles.isPending,
      tone: "success" as const,
    },
  ].filter((s) => !!s);

  return (
    <>
      <PageHeader
        title={`Welcome, ${user?.full_name.split(" ")[0] ?? ""}`}
        description={
          <>
            You are {household.my_role?.code === "admin" ? "the" : "a"}{" "}
            <strong className="font-semibold text-foreground">{household.my_role?.name}</strong> of {household.name}.
          </>
        }
        actions={
          <>
            {can("people.manage") && (
              <Button variant="outline" asChild>
                <Link href={`${base}/people`}>
                  <HeartHandshake aria-hidden /> Add person
                </Link>
              </Button>
            )}
            {can("member.invite") && (
              <Button asChild>
                <Link href={`${base}/members`}>
                  <UserPlus aria-hidden /> Invite member
                </Link>
              </Button>
            )}
          </>
        }
      />

      {/* Summary cards: as many per row as fit */}
      <div className="grid-auto-fit gap-3 [--min:8.5rem] sm:gap-4 md:[--min:11rem]">
        {stats.map((s) => (
          <StatCard key={s.label} {...s} />
        ))}
      </div>

      {/* Main dashboard grid: one column on phones/tablets, 2/3 + 1/3 from desktop */}
      <div className="grid min-w-0 gap-(--section-gap) xl:grid-cols-[minmax(0,2fr)_minmax(20rem,1fr)]">
        <div className="flex min-w-0 flex-col gap-(--section-gap)">
          {can("dashboard.view") && <MoneyOverview />}

          {can("audit.view") && (
            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Recent activity</CardTitle>
                  <CardDescription>The latest changes in this household</CardDescription>
                </div>
                <Button variant="ghost" size="sm" asChild className="-mr-2">
                  <Link href={`${base}/activity`}>
                    View all <ArrowRight aria-hidden />
                  </Link>
                </Button>
              </CardHeader>
              <div className="pt-2">
                {activity.isPending ? (
                  <ListSkeleton rows={3} />
                ) : activity.isError ? (
                  <div className="p-4 sm:p-5">
                    <ErrorState error={activity.error} onRetry={() => activity.refetch()} />
                  </div>
                ) : activity.data.results.length === 0 ? (
                  <EmptyState icon={History} title="No activity yet" />
                ) : (
                  <ul className="divide-y border-t">
                    {activity.data.results.slice(0, 5).map((entry) => (
                      <li key={entry.id} className="flex items-center gap-3 px-4 py-3 sm:px-5">
                        <Avatar name={entry.actor_name ?? "System"} size="sm" />
                        <div className="min-w-0 flex-1 text-sm">
                          <span className="font-semibold">{entry.actor_name ?? "System"}</span>{" "}
                          {activityLabel(entry.action)}
                          <time className="block text-xs text-muted-foreground sm:hidden" dateTime={entry.created_at}>
                            {formatDateTime(entry.created_at)}
                          </time>
                        </div>
                        <time className="hidden shrink-0 text-xs text-muted-foreground sm:block" dateTime={entry.created_at}>
                          {formatDateTime(entry.created_at)}
                        </time>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </Card>
          )}
        </div>

        {/* Side column: becomes two side-by-side cards on tablets */}
        <div className="grid-auto-fit content-start gap-(--section-gap) [--min:18rem] xl:flex xl:flex-col">
          {can("budget.view") && <BudgetCard />}
          {(can("recurring.confirm") || can("recurring.manage")) && <UpcomingCard />}
          {can("bill.view") && <BillsCard />}
          {can("loan.view") && <LoansCard />}
          {can("support.view") && <SupportCard />}
          {can("project.view") && <ProjectsCard />}
          {steps.length > 1 && doneCount < steps.length && (
            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Getting started</CardTitle>
                  <CardDescription>
                    {doneCount} of {steps.length} done
                  </CardDescription>
                </div>
              </CardHeader>
              <CardContent className="flex flex-col gap-4">
                <div
                  className="h-2 overflow-hidden rounded-full bg-muted"
                  role="progressbar"
                  aria-valuemin={0}
                  aria-valuemax={steps.length}
                  aria-valuenow={doneCount}
                  aria-label="Setup progress"
                >
                  <div
                    className="h-full rounded-full bg-primary transition-[width]"
                    style={{ width: `${(doneCount / steps.length) * 100}%` }}
                  />
                </div>
                <ul className="flex flex-col gap-1">
                  {steps.map((step) => (
                    <li key={step.label}>
                      {step.done || !step.href ? (
                        <span className="flex min-h-10 items-center gap-3 text-sm">
                          {step.done ? (
                            <CircleCheck className="size-5 shrink-0 text-success" aria-label="Done" />
                          ) : (
                            <Circle className="size-5 shrink-0 text-subtle-foreground" aria-label="To do" />
                          )}
                          <span className={step.done ? "text-muted-foreground line-through" : ""}>{step.label}</span>
                        </span>
                      ) : (
                        <Link
                          href={`${base}${step.href}`}
                          className="-mx-2 flex min-h-10 items-center gap-3 rounded-md px-2 text-sm font-semibold text-primary hover:bg-accent"
                        >
                          <Circle className="size-5 shrink-0 text-subtle-foreground" aria-label="To do" />
                          <span className="flex-1">{step.label}</span>
                          <ArrowRight className="size-4 shrink-0" aria-hidden />
                        </Link>
                      )}
                    </li>
                  ))}
                </ul>
              </CardContent>
            </Card>
          )}

          <Card>
            <CardHeader>
              <CardTitle>Household details</CardTitle>
              <Button variant="ghost" size="sm" asChild className="-mr-2">
                <Link href={`${base}/settings`}>Settings</Link>
              </Button>
            </CardHeader>
            <CardContent>
              <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-3 text-sm">
                <dt className="text-muted-foreground">Currency</dt>
                <dd className="text-right font-semibold">₹ {household.currency}</dd>
                <dt className="text-muted-foreground">Time zone</dt>
                <dd className="truncate text-right font-semibold">{household.timezone}</dd>
                <dt className="text-muted-foreground">Financial year</dt>
                <dd className="text-right font-semibold">Starts {MONTHS[household.fy_start_month - 1]}</dd>
                <dt className="text-muted-foreground">Status</dt>
                <dd className="text-right font-semibold">{household.status === "ACTIVE" ? "Active" : "Suspended"}</dd>
              </dl>
            </CardContent>
          </Card>
        </div>
      </div>
    </>
  );
}
