"use client";

/** Home projects (design W9): estimate vs spent for every project. */
import { useQuery } from "@tanstack/react-query";
import { ChevronRight, Hammer, Plus, ReceiptText, Wallet } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { PageHeader, Section } from "@/components/layout/page-header";
import { ProjectIcon, ProjectStatusBadge, SpentBar } from "@/components/money/project-bits";
import { NewProjectDialog } from "@/components/money/project-forms";
import { StatCard } from "@/components/stat-card";
import { EmptyState, ErrorState, ListSkeleton } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { projectApi, type Project } from "@/lib/api";
import { useHousehold } from "@/lib/household";
import { formatINR, moneyKeys, shortDate } from "@/lib/money";

const CLOSED = ["COMPLETED", "CANCELLED"];

export default function ProjectsPage() {
  const { householdId, can } = useHousehold();
  const router = useRouter();
  const base = `/${householdId}`;
  const [adding, setAdding] = useState(false);
  const projects = useQuery({ queryKey: moneyKeys.projects(householdId, "all"), queryFn: () => projectApi.list(householdId) });
  const all = projects.data ?? [];
  const open = all.filter((p) => !CLOSED.includes(p.status));
  const done = all.filter((p) => CLOSED.includes(p.status));
  const sum = (rows: Project[], key: "estimate" | "actual") => rows.reduce((t, p) => t + Number(p.figures[key]), 0);
  const addButton = can("project.manage") && (
    <Button onClick={() => setAdding(true)}>
      <Plus aria-hidden /> Start a project
    </Button>
  );

  return (
    <>
      <PageHeader
        title="Home projects"
        description="Repairs, painting, furniture and renovation. Compare what you planned to spend with what you have paid so far."
        actions={addButton}
      />

      {open.length > 0 && (
        <div className="grid-auto-fit gap-3 [--min:9.5rem] sm:gap-4 md:[--min:12rem]">
          <StatCard label="Active projects" value={open.length} hint={`${done.length} finished`} icon={Hammer} />
          <StatCard label="Estimated" value={formatINR(sum(open, "estimate"), { whole: true })} hint="For active projects" icon={Wallet} tone="info" />
          <StatCard
            label="Paid so far"
            value={formatINR(sum(open, "actual"), { whole: true })}
            hint={`${formatINR(Math.max(sum(open, "estimate") - sum(open, "actual"), 0), { whole: true })} still to pay`}
            icon={ReceiptText}
            tone="warning"
          />
        </div>
      )}

      {projects.isPending ? (
        <Card>
          <ListSkeleton />
        </Card>
      ) : projects.isError ? (
        <Card className="p-4 sm:p-5">
          <ErrorState error={projects.error} onRetry={() => projects.refetch()} />
        </Card>
      ) : all.length === 0 ? (
        <Card>
          <EmptyState
            icon={Hammer}
            title="No home projects yet"
            description="Planning waterproofing, painting or new furniture? Write down the estimate, then record each payment. You will always know what is left to pay."
            action={addButton}
          />
        </Card>
      ) : (
        <>
          {open.length > 0 ? <ProjectList projects={open} base={base} /> : <p className="text-sm text-muted-foreground">No active projects.</p>}
          {done.length > 0 && (
            <Section title="Finished and cancelled">
              <ProjectList projects={done} base={base} />
            </Section>
          )}
        </>
      )}

      <Dialog open={adding} onOpenChange={setAdding}>
        {adding && (
          <NewProjectDialog
            onCancel={() => setAdding(false)}
            onDone={(p) => {
              setAdding(false);
              router.push(`${base}/projects/${p.id}`);
            }}
          />
        )}
      </Dialog>
    </>
  );
}

function ProjectList({ projects, base }: { projects: Project[]; base: string }) {
  return (
    <Card className="overflow-hidden">
      <ul className="divide-y">
        {projects.map((p) => {
          const f = p.figures;
          return (
            <li key={p.id}>
              <Link
                href={`${base}/projects/${p.id}`}
                className="flex items-center gap-3 px-4 py-4 transition-colors hover:bg-muted/50 focus-visible:bg-muted/50 focus-visible:outline-none sm:gap-4 sm:px-5"
              >
                <ProjectIcon type={p.project_type} />
                <div className="flex min-w-0 flex-1 flex-col gap-2">
                  <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
                    <span className="min-w-0">
                      <span className="flex flex-wrap items-center gap-2">
                        <span className="truncate font-semibold">{p.name}</span>
                        <ProjectStatusBadge status={p.status} />
                      </span>
                      <span className="block truncate text-xs text-muted-foreground">
                        {p.project_type_label}
                        {p.contractor_name && ` · ${p.contractor_name}`}
                        {p.start_date && ` · from ${shortDate(p.start_date)}`}
                      </span>
                    </span>
                    <span className="ml-auto text-right">
                      <span className="block font-heading text-lg font-semibold tabular-nums">{formatINR(f.actual, { whole: true })}</span>
                      <span className="block text-xs text-muted-foreground">of {formatINR(f.estimate, { whole: true })}</span>
                    </span>
                  </div>
                  <SpentBar percent={f.percent} over={f.over_budget} label={`${p.name} spent`} />
                  <div className="flex flex-wrap justify-between gap-x-4 gap-y-1 text-xs text-muted-foreground">
                    <span>
                      {f.payment_count} payment{f.payment_count === 1 ? "" : "s"}
                    </span>
                    {f.over_budget ? (
                      <span className="font-semibold text-destructive">{formatINR(-Number(f.remaining), { whole: true })} over the estimate</span>
                    ) : (
                      <span>{formatINR(f.remaining, { whole: true })} left in the estimate</span>
                    )}
                  </div>
                </div>
                <ChevronRight className="size-4 shrink-0 text-muted-foreground" aria-hidden />
              </Link>
            </li>
          );
        })}
      </ul>
    </Card>
  );
}
