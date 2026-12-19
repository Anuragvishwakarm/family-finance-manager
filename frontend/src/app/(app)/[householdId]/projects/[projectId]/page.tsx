"use client";

/**
 * One home project (design W9): estimate vs spent, each estimate line and
 * payment stage with what is paid against it, and every payment.
 */
import { useQuery } from "@tanstack/react-query";
import { CalendarCheck, CircleCheck, Pencil, Plus, ReceiptText, Trash2, Undo2, Wallet } from "lucide-react";
import { useParams } from "next/navigation";
import { useState } from "react";

import { ConfirmDialog } from "@/components/confirm-dialog";
import { DataTable } from "@/components/data-table";
import { PageHeader, Section } from "@/components/layout/page-header";
import { ProjectIcon, ProjectStatusBadge, SpentBar, lineTypeLabel } from "@/components/money/project-bits";
import { AddItemDialog, EditProjectDialog, ProjectPayDialog, useProjectMutation } from "@/components/money/project-forms";
import { StatCard } from "@/components/stat-card";
import { ErrorState, ListSkeleton } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { projectApi, type Project, type ProjectPayment } from "@/lib/api";
import { useHousehold } from "@/lib/household";
import { formatINR, moneyKeys, shortDate, todayISO } from "@/lib/money";

type Action = "pay" | "edit" | "line" | "stage" | null;

export default function ProjectPage() {
  const { projectId } = useParams<{ projectId: string }>();
  const { householdId, household, can } = useHousehold();
  const today = todayISO(household?.timezone);
  const [action, setAction] = useState<Action>(null);
  const project = useQuery({ queryKey: moneyKeys.project(householdId, projectId), queryFn: () => projectApi.get(householdId, projectId) });
  const complete = useProjectMutation(() => projectApi.update(householdId, projectId, { status: "COMPLETED", version: project.data?.version }));

  if (project.isPending) return <ListSkeleton />;
  if (project.isError) return <ErrorState error={project.error} onRetry={() => project.refetch()} />;
  const p = project.data;
  const s = p.summary!;
  const closed = p.status === "COMPLETED" || p.status === "CANCELLED";
  const manage = can("project.manage");
  const lineName = new Map(s.cost_lines.map((l) => [l.id, l.description]));
  const stageName = new Map(s.milestones.map((m) => [m.id, m.name]));

  return (
    <>
      <PageHeader
        back={{ href: `/${householdId}/projects`, label: "Home projects" }}
        title={
          <span className="flex items-center gap-3">
            <ProjectIcon type={p.project_type} className="hidden sm:flex" />
            {p.name}
          </span>
        }
        description={
          <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <ProjectStatusBadge status={p.status} />
            {p.project_type_label} · {p.category}
            {p.contractor_name && ` · ${p.contractor_name}`}
            {p.start_date && ` · ${shortDate(p.start_date)}${p.end_date ? ` to ${shortDate(p.end_date)}` : " onwards"}`}
          </span>
        }
        actions={
          manage && (
            <>
              {!closed && <Button onClick={() => setAction("pay")}>Record payment</Button>}
              {!closed && s.payment_count > 0 && (
                <ConfirmDialog
                  trigger={
                    <Button variant="outline">
                      <CircleCheck aria-hidden /> Mark finished
                    </Button>
                  }
                  title="Mark this project as finished?"
                  description={`${formatINR(s.actual, { whole: true })} spent against an estimate of ${formatINR(s.estimate, { whole: true })}. You can reopen it later from Edit.`}
                  confirmLabel="Mark finished"
                  destructive={false}
                  isPending={complete.isPending}
                  error={complete.error}
                  onConfirm={() => complete.mutate(undefined)}
                />
              )}
              <Button variant="ghost" size="icon-sm" aria-label="Edit project" onClick={() => setAction("edit")}>
                <Pencil aria-hidden />
              </Button>
            </>
          )
        }
      />

      <div className="grid-auto-fit gap-3 [--min:9.5rem] sm:gap-4 md:[--min:12rem]">
        <StatCard label="Estimate" value={formatINR(s.estimate, { whole: true })} hint={p.estimated_budget ? "Total you set" : "Sum of the lines"} icon={Wallet} tone="info" />
        <StatCard label="Paid so far" value={formatINR(s.actual, { whole: true })} hint={`${s.payment_count} payment${s.payment_count === 1 ? "" : "s"}`} icon={ReceiptText} tone="warning" />
        <StatCard
          label={s.over_budget ? "Over the estimate" : "Left in the estimate"}
          value={formatINR(Math.abs(Number(s.remaining)), { whole: true })}
          hint={s.over_budget ? "Spent more than planned" : s.percent !== null ? `${s.percent}% used` : undefined}
          icon={CalendarCheck}
          tone={s.over_budget ? "warning" : "success"}
        />
      </div>

      <Card className="flex flex-col gap-3 p-4 sm:p-5">
        <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
          <span className="font-semibold">{s.percent ?? 0}% of the estimate spent</span>
          {s.over_budget && <span className="font-semibold text-destructive">Over budget by {formatINR(-Number(s.remaining), { whole: true })}</span>}
        </div>
        <SpentBar percent={s.percent} over={s.over_budget} label="Estimate spent" />
        {p.notes && <p className="text-sm text-muted-foreground">{p.notes}</p>}
      </Card>

      <div className="grid min-w-0 gap-(--section-gap) xl:grid-cols-2">
        <Section
          title="Estimate"
          description="Material, labour and other costs, and what is paid against each."
          actions={manage && !closed ? <Button variant="outline" size="sm" onClick={() => setAction("line")}><Plus aria-hidden /> Add line</Button> : undefined}
        >
          <Card className="overflow-hidden">
            {s.cost_lines.length === 0 ? (
              <p className="p-4 text-sm text-muted-foreground sm:p-5">One total estimate. Add lines to split it into material, labour and other.</p>
            ) : (
              <DataTable
                caption="Estimate lines"
                rows={s.cost_lines}
                rowKey={(l) => l.id}
                columns={[
                  { key: "what", header: "What for", cell: (l) => <LineName type={lineTypeLabel(l.line_type)} name={l.description} /> },
                  { key: "est", header: "Estimate", align: "right", cell: (l) => <span className="tabular-nums">{formatINR(l.estimated_amount)}</span> },
                  { key: "paid", header: "Paid", align: "right", cell: (l) => <Paid paid={l.actual} planned={l.estimated_amount} /> },
                  { key: "del", header: <span className="sr-only">Actions</span>, align: "right", cell: (l) => <RemoveItem project={p} id={l.id} name={l.description} kind="line" paid={l.actual} /> },
                ]}
                mobileRow={(l) => (
                  <div className="flex items-center justify-between gap-3">
                    <LineName type={lineTypeLabel(l.line_type)} name={l.description} />
                    <div className="flex items-center gap-1 text-right">
                      <div>
                        <Paid paid={l.actual} planned={l.estimated_amount} />
                        <div className="text-xs text-muted-foreground tabular-nums">of {formatINR(l.estimated_amount)}</div>
                      </div>
                      <RemoveItem project={p} id={l.id} name={l.description} kind="line" paid={l.actual} />
                    </div>
                  </div>
                )}
              />
            )}
          </Card>
          {s.cost_lines.length > 0 && Number(s.unassigned) > 0 && (
            <p className="text-xs text-muted-foreground">{formatINR(s.unassigned)} paid without choosing a line.</p>
          )}
        </Section>

        <Section
          title="Payment stages"
          description="What you agreed to pay and when."
          actions={manage && !closed ? <Button variant="outline" size="sm" onClick={() => setAction("stage")}><Plus aria-hidden /> Add stage</Button> : undefined}
        >
          <Card className="overflow-hidden">
            {s.milestones.length === 0 ? (
              <p className="p-4 text-sm text-muted-foreground sm:p-5">No payment stages. Add advance, midway and final payments to track them.</p>
            ) : (
              <DataTable
                caption="Payment stages"
                rows={s.milestones}
                rowKey={(m) => m.id}
                columns={[
                  { key: "name", header: "Stage", cell: (m) => <span className="font-medium">{m.name}</span> },
                  { key: "due", header: "Due", hideBelow: "md", cell: (m) => (m.due_date ? shortDate(m.due_date) : <span className="text-muted-foreground">–</span>) },
                  { key: "planned", header: "Amount", align: "right", cell: (m) => <span className="tabular-nums">{formatINR(m.planned_amount)}</span> },
                  { key: "status", header: "Status", cell: (m) => <StageBadge status={m.status} paid={m.paid} /> },
                  { key: "del", header: <span className="sr-only">Actions</span>, align: "right", cell: (m) => <RemoveItem project={p} id={m.id} name={m.name} kind="stage" paid={m.paid} /> },
                ]}
                mobileRow={(m) => (
                  <div className="flex items-center justify-between gap-3">
                    <div className="min-w-0">
                      <div className="font-medium">{m.name}</div>
                      <div className="text-xs text-muted-foreground">
                        {formatINR(m.planned_amount)}
                        {m.due_date && ` · due ${shortDate(m.due_date)}`}
                      </div>
                    </div>
                    <div className="flex items-center gap-1">
                      <StageBadge status={m.status} paid={m.paid} />
                      <RemoveItem project={p} id={m.id} name={m.name} kind="stage" paid={m.paid} />
                    </div>
                  </div>
                )}
              />
            )}
          </Card>
        </Section>
      </div>

      <Section title="Payments" description="Each one is an expense in your ledger.">
        <Card className="overflow-hidden">
          {(p.payments ?? []).length === 0 ? (
            <p className="p-4 text-sm text-muted-foreground sm:p-5">No payments yet.</p>
          ) : (
            <DataTable
              caption="Project payments"
              rows={p.payments!}
              rowKey={(t) => t.id}
              columns={[
                { key: "date", header: "Date", cell: (t) => <span className="whitespace-nowrap">{shortDate(t.txn_date)}</span> },
                { key: "what", header: "For", cell: (t) => <PaymentFor t={t} lineName={lineName} stageName={stageName} /> },
                { key: "how", header: "Paid from", hideBelow: "lg", cell: (t) => <span className="text-muted-foreground">{[t.payment_method, t.paid_by].filter(Boolean).join(" · ") || "–"}</span> },
                { key: "amount", header: "Amount", align: "right", cell: (t) => <Amount t={t} /> },
                { key: "undo", header: <span className="sr-only">Actions</span>, align: "right", cell: (t) => <VoidPayment project={p} t={t} /> },
              ]}
              mobileRow={(t) => (
                <div className="flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <div className="font-semibold">{shortDate(t.txn_date)}</div>
                    <PaymentFor t={t} lineName={lineName} stageName={stageName} />
                  </div>
                  <div className="flex items-center gap-1">
                    <Amount t={t} />
                    <VoidPayment project={p} t={t} />
                  </div>
                </div>
              )}
            />
          )}
        </Card>
      </Section>

      <Dialog open={action !== null} onOpenChange={(o) => !o && setAction(null)}>
        {action === "pay" && <ProjectPayDialog project={p} today={today} onDone={() => setAction(null)} />}
        {action === "edit" && <EditProjectDialog project={p} onDone={() => setAction(null)} />}
        {action === "line" && <AddItemDialog project={p} kind="line" onDone={() => setAction(null)} />}
        {action === "stage" && <AddItemDialog project={p} kind="stage" onDone={() => setAction(null)} />}
      </Dialog>
    </>
  );
}

function LineName({ type, name }: { type: string; name: string }) {
  return (
    <span className="min-w-0">
      <span className="block truncate font-medium">{name}</span>
      <span className="block text-xs text-muted-foreground">{type}</span>
    </span>
  );
}

function Paid({ paid, planned }: { paid: string; planned: string }) {
  const over = Number(paid) > Number(planned);
  return (
    <span className={over ? "font-semibold text-destructive tabular-nums" : "font-semibold tabular-nums"}>
      {formatINR(paid)}
      {over && <span className="ml-1 text-xs font-medium">over</span>}
    </span>
  );
}

function StageBadge({ status, paid }: { status: "PAID" | "PARTIALLY_PAID" | "PENDING"; paid: string }) {
  if (status === "PAID") return <Badge variant="success">Paid</Badge>;
  if (status === "PARTIALLY_PAID") return <Badge variant="warning">{formatINR(paid)} paid</Badge>;
  return <Badge variant="muted">To pay</Badge>;
}

function PaymentFor({ t, lineName, stageName }: { t: ProjectPayment; lineName: Map<string, string>; stageName: Map<string, string> }) {
  const tags = [t.cost_line_id && lineName.get(t.cost_line_id), t.milestone_id && stageName.get(t.milestone_id)].filter(Boolean);
  return (
    <span className="flex min-w-0 flex-col">
      <span className="truncate text-sm">{t.description}</span>
      {(tags.length > 0 || t.is_void) && (
        <span className="flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
          {tags.join(" · ")}
          {t.is_void && <Badge variant="danger">Voided</Badge>}
        </span>
      )}
    </span>
  );
}

function Amount({ t }: { t: ProjectPayment }) {
  return <span className={t.is_void ? "line-through text-subtle-foreground tabular-nums" : "font-semibold tabular-nums"}>{formatINR(t.amount)}</span>;
}

function VoidPayment({ project, t }: { project: Project; t: ProjectPayment }) {
  const { householdId, can } = useHousehold();
  const undo = useProjectMutation(() => projectApi.voidPayment(householdId, project.id, t.id));
  if (!can("project.manage") || t.is_void) return null;
  return (
    <ConfirmDialog
      trigger={
        <Button size="sm" variant="ghost" aria-label={`Void payment of ${formatINR(t.amount)}`}>
          <Undo2 aria-hidden />
        </Button>
      }
      title="Void this payment?"
      description={`${formatINR(t.amount)} on ${shortDate(t.txn_date)}. Its expense entry is voided too, and the project totals go down.`}
      confirmLabel="Void payment"
      pendingLabel="Voiding…"
      isPending={undo.isPending}
      error={undo.error}
      onConfirm={() => undo.mutate(undefined)}
    />
  );
}

function RemoveItem({ project, id, name, kind, paid }: { project: Project; id: string; name: string; kind: "line" | "stage"; paid: string }) {
  const { householdId, can } = useHousehold();
  const remove = useProjectMutation(() =>
    kind === "line" ? projectApi.removeLine(householdId, project.id, id) : projectApi.removeMilestone(householdId, project.id, id),
  );
  if (!can("project.manage") || Number(paid) > 0 || project.status === "COMPLETED" || project.status === "CANCELLED") return null;
  return (
    <ConfirmDialog
      trigger={
        <Button size="sm" variant="ghost" aria-label={`Remove ${name}`}>
          <Trash2 aria-hidden />
        </Button>
      }
      title={kind === "line" ? "Remove this estimate line?" : "Remove this payment stage?"}
      description={`${name} will be removed from the project.`}
      confirmLabel="Remove"
      pendingLabel="Removing…"
      isPending={remove.isPending}
      error={remove.error}
      onConfirm={() => remove.mutate(undefined)}
    />
  );
}
