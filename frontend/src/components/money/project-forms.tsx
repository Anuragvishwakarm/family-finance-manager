"use client";

/**
 * Home project forms (design W9): start a project with its estimate split into
 * material / labour / other lines and payment milestones, record a payment,
 * edit details, add a line or a milestone.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, X } from "lucide-react";
import { useState } from "react";

import { InlineError } from "@/components/error-text";
import { FormField, FormGrid } from "@/components/form-field";
import { LINE_TYPES, PROJECT_TYPES, STATUSES, lineTypeLabel } from "@/components/money/project-bits";
import { Segmented } from "@/components/money/segmented";
import { Button } from "@/components/ui/button";
import {
  DialogBody,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/select";
import {
  ApiError,
  householdApi,
  moneyApi,
  projectApi,
  type CostLineType,
  type Project,
  type ProjectInput,
  type ProjectStatus,
  type ProjectType,
} from "@/lib/api";
import { keys, useHousehold } from "@/lib/household";
import { categoryTree, formatINR, moneyKeys } from "@/lib/money";

const money = (v: string) => v.replace(/[^\d.]/g, "");

export function fieldErrorOf(error: unknown) {
  return (n: string) => {
    const v = error instanceof ApiError ? error.fields[n]?.[0] : undefined;
    return typeof v === "string" ? v : undefined;
  };
}

export function generalError(error: unknown) {
  return error instanceof ApiError && Object.keys(error.fields).length ? null : error;
}

export function useProjectMutation<T, R = unknown>(fn: (input: T) => Promise<R>, onDone?: (result: R) => void) {
  const { householdId } = useHousehold();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: (result) => {
      queryClient.invalidateQueries({ queryKey: moneyKeys.all(householdId) });
      onDone?.(result);
    },
  });
}

function useExpenseCategories() {
  const { householdId } = useHousehold();
  const q = useQuery({
    queryKey: [...moneyKeys.categories(householdId), "EXPENSE"],
    queryFn: () => moneyApi.categories(householdId, { kind: "EXPENSE" }),
  });
  return categoryTree(q.data ?? []);
}

function useContractors() {
  const { householdId } = useHousehold();
  return useQuery({ queryKey: moneyKeys.contractors(householdId), queryFn: () => projectApi.contractors(householdId) }).data ?? [];
}

type Line = { line_type: CostLineType; description: string; amount: string };
type Stage = { name: string; amount: string; due_date: string };

const NEW = "__new__";

/** Start a project. The estimate is one total, or lines that add up to it. */
export function NewProjectDialog({ onDone, onCancel }: { onDone: (p: Project) => void; onCancel: () => void }) {
  const { householdId } = useHousehold();
  const tree = useExpenseCategories();
  const contractors = useContractors();
  const home = tree.find((c) => c.name === "Home maintenance") ?? tree.find((c) => c.name === "Housing");
  const [f, setF] = useState({
    name: "",
    project_type: "WATERPROOFING" as ProjectType,
    contractor: "",
    new_contractor: "",
    new_trade: "",
    category_id: "",
    subcategory_id: "",
    start_date: "",
    mode: "lines" as "lines" | "total",
    total: "",
    notes: "",
  });
  const [lines, setLines] = useState<Line[]>([
    { line_type: "MATERIAL", description: "Material", amount: "" },
    { line_type: "LABOUR", description: "Labour", amount: "" },
  ]);
  const [stages, setStages] = useState<Stage[]>([]);
  const set = (patch: Partial<typeof f>) => setF({ ...f, ...patch });
  const categoryId = f.category_id || home?.id || "";
  const category = tree.find((c) => c.id === categoryId);
  const linesTotal = lines.reduce((sum, l) => sum + Number(l.amount || 0), 0);
  const estimate = f.mode === "lines" ? linesTotal : Number(f.total || 0);
  const planned = stages.reduce((sum, s) => sum + Number(s.amount || 0), 0);

  const save = useProjectMutation(async () => {
    let contractorId: string | null = f.contractor && f.contractor !== NEW ? f.contractor : null;
    if (f.contractor === NEW && f.new_contractor.trim()) {
      const c = await projectApi.addContractor(householdId, { name: f.new_contractor.trim(), trade: f.new_trade.trim() });
      contractorId = c.id;
    }
    const body: ProjectInput = {
      name: f.name,
      project_type: f.project_type,
      contractor_id: contractorId,
      category_id: categoryId || undefined,
      subcategory_id: f.subcategory_id || null,
      start_date: f.start_date || null,
      notes: f.notes,
      estimated_budget: f.mode === "total" ? f.total || null : null,
      cost_lines:
        f.mode === "lines"
          ? lines
              .filter((l) => l.description.trim() && Number(l.amount) > 0)
              .map((l) => ({ line_type: l.line_type, description: l.description.trim(), estimated_amount: l.amount }))
          : [],
      milestones: stages
        .filter((s) => s.name.trim() && Number(s.amount) > 0)
        .map((s) => ({ name: s.name.trim(), planned_amount: s.amount, due_date: s.due_date || null })),
    };
    return projectApi.create(householdId, body);
  }, onDone);
  const err = fieldErrorOf(save.error);

  return (
    <DialogContent size="lg">
      <form className="flex min-h-0 flex-1 flex-col" onSubmit={(e) => { e.preventDefault(); save.mutate(undefined); }}>
        <DialogHeader>
          <DialogTitle>Start a home project</DialogTitle>
          <DialogDescription>
            Waterproofing, painting, new furniture… Write down the estimate, then record each payment as you make it. Payments show up as ordinary
            expenses, so nothing is counted twice.
          </DialogDescription>
        </DialogHeader>
        <DialogBody className="flex flex-col gap-5">
          <FormGrid>
            <FormField id="prj-name" label="Project name" error={err("name")} className="col-span-full">
              <Input id="prj-name" required placeholder="Roof waterproofing" value={f.name} onChange={(e) => set({ name: e.target.value })} />
            </FormField>
            <FormField id="prj-type" label="Type of work">
              <NativeSelect id="prj-type" value={f.project_type} onChange={(e) => set({ project_type: e.target.value as ProjectType })}>
                {PROJECT_TYPES.map((t) => (
                  <option key={t.value} value={t.value}>
                    {t.label}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField id="prj-contractor" label="Contractor" optional>
              <NativeSelect id="prj-contractor" value={f.contractor} onChange={(e) => set({ contractor: e.target.value })}>
                <option value="">None or not decided</option>
                {contractors.filter((c) => c.is_active).map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                    {c.trade && ` (${c.trade})`}
                  </option>
                ))}
                <option value={NEW}>+ Add a new contractor</option>
              </NativeSelect>
            </FormField>
            {f.contractor === NEW && (
              <>
                <FormField id="prj-c-name" label="Contractor's name">
                  <Input id="prj-c-name" required value={f.new_contractor} onChange={(e) => set({ new_contractor: e.target.value })} />
                </FormField>
                <FormField id="prj-c-trade" label="Trade" optional>
                  <Input id="prj-c-trade" placeholder="Mason, plumber, painter" value={f.new_trade} onChange={(e) => set({ new_trade: e.target.value })} />
                </FormField>
              </>
            )}
            <FormField id="prj-category" label="Expense category" hint="Every payment is recorded as an expense in this category." error={err("category_id")}>
              <NativeSelect id="prj-category" value={categoryId} onChange={(e) => set({ category_id: e.target.value, subcategory_id: "" })}>
                {tree.filter((c) => !c.is_archived).map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            {category && category.children.length > 0 && (
              <FormField id="prj-sub" label="Sub-category" optional error={err("subcategory_id")}>
                <NativeSelect id="prj-sub" value={f.subcategory_id} onChange={(e) => set({ subcategory_id: e.target.value })}>
                  <option value="">None</option>
                  {category.children.filter((c) => !c.is_archived).map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </NativeSelect>
              </FormField>
            )}
            <FormField id="prj-start" label="Start date" optional hint="Set on the first payment if left empty.">
              <Input id="prj-start" type="date" value={f.start_date} onChange={(e) => set({ start_date: e.target.value })} />
            </FormField>
          </FormGrid>

          <section className="flex flex-col gap-3 rounded-md border p-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h3 className="text-sm font-semibold">Estimate</h3>
              <Segmented
                label="How to enter the estimate"
                value={f.mode}
                onChange={(mode) => set({ mode })}
                options={[
                  { value: "lines", label: "Split it up" },
                  { value: "total", label: "One total" },
                ]}
              />
            </div>
            {f.mode === "total" ? (
              <FormField id="prj-total" label="Total estimate (₹)" error={err("estimated_budget")}>
                <Input id="prj-total" inputMode="decimal" required value={f.total} onChange={(e) => set({ total: money(e.target.value) })} />
              </FormField>
            ) : (
              <>
                <ul className="flex flex-col gap-3">
                  {lines.map((line, i) => (
                    <li key={i} className="grid grid-cols-[minmax(0,8.5rem)_minmax(0,1fr)] items-end gap-2 sm:grid-cols-[8.5rem_minmax(0,1fr)_8rem_auto]">
                      <FormField id={`line-type-${i}`} label="Type">
                        <NativeSelect
                          id={`line-type-${i}`}
                          value={line.line_type}
                          onChange={(e) => setLines(lines.map((l, j) => (j === i ? { ...l, line_type: e.target.value as CostLineType } : l)))}
                        >
                          {LINE_TYPES.map((t) => (
                            <option key={t.value} value={t.value}>
                              {t.label}
                            </option>
                          ))}
                        </NativeSelect>
                      </FormField>
                      <FormField id={`line-desc-${i}`} label="What for">
                        <Input
                          id={`line-desc-${i}`}
                          value={line.description}
                          onChange={(e) => setLines(lines.map((l, j) => (j === i ? { ...l, description: e.target.value } : l)))}
                        />
                      </FormField>
                      <FormField id={`line-amt-${i}`} label="Amount (₹)">
                        <Input
                          id={`line-amt-${i}`}
                          inputMode="decimal"
                          value={line.amount}
                          onChange={(e) => setLines(lines.map((l, j) => (j === i ? { ...l, amount: money(e.target.value) } : l)))}
                        />
                      </FormField>
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon-sm"
                        className="mb-1 justify-self-end"
                        aria-label={`Remove ${line.description || "line"}`}
                        onClick={() => setLines(lines.filter((_, j) => j !== i))}
                      >
                        <X aria-hidden />
                      </Button>
                    </li>
                  ))}
                </ul>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <Button type="button" variant="outline" size="sm" onClick={() => setLines([...lines, { line_type: "OTHER", description: "", amount: "" }])}>
                    <Plus aria-hidden /> Add a line
                  </Button>
                  <span className="text-sm">
                    Total <span className="font-heading text-lg font-semibold tabular-nums">{formatINR(linesTotal)}</span>
                  </span>
                </div>
                {err("estimated_budget") && <p className="text-xs font-medium text-destructive">{err("estimated_budget")}</p>}
              </>
            )}
          </section>

          <section className="flex flex-col gap-3 rounded-md border p-4">
            <div>
              <h3 className="text-sm font-semibold">Payment stages <span className="font-normal text-subtle-foreground">(optional)</span></h3>
              <p className="text-xs text-muted-foreground">For example: advance, midway, on completion. Helps you see what is still to pay.</p>
            </div>
            {stages.length > 0 && (
              <ul className="flex flex-col gap-3">
                {stages.map((s, i) => (
                  <li key={i} className="grid grid-cols-[minmax(0,1fr)_minmax(0,7rem)] items-end gap-2 sm:grid-cols-[minmax(0,1fr)_8rem_10rem_auto]">
                    <FormField id={`ms-name-${i}`} label="Stage">
                      <Input id={`ms-name-${i}`} value={s.name} onChange={(e) => setStages(stages.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)))} />
                    </FormField>
                    <FormField id={`ms-amt-${i}`} label="Amount (₹)">
                      <Input
                        id={`ms-amt-${i}`}
                        inputMode="decimal"
                        value={s.amount}
                        onChange={(e) => setStages(stages.map((x, j) => (j === i ? { ...x, amount: money(e.target.value) } : x)))}
                      />
                    </FormField>
                    <FormField id={`ms-due-${i}`} label="Due" optional>
                      <Input id={`ms-due-${i}`} type="date" value={s.due_date} onChange={(e) => setStages(stages.map((x, j) => (j === i ? { ...x, due_date: e.target.value } : x)))} />
                    </FormField>
                    <Button type="button" variant="ghost" size="icon-sm" className="mb-1 justify-self-end" aria-label={`Remove ${s.name || "stage"}`} onClick={() => setStages(stages.filter((_, j) => j !== i))}>
                      <X aria-hidden />
                    </Button>
                  </li>
                ))}
              </ul>
            )}
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap gap-2">
                <Button type="button" variant="outline" size="sm" onClick={() => setStages([...stages, { name: "", amount: "", due_date: "" }])}>
                  <Plus aria-hidden /> Add a stage
                </Button>
                {stages.length === 0 && estimate > 0 && (
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() =>
                      setStages([
                        { name: "Advance", amount: String(Math.round(estimate * 0.4)), due_date: "" },
                        { name: "Midway", amount: String(Math.round(estimate * 0.4)), due_date: "" },
                        { name: "On completion", amount: String(estimate - 2 * Math.round(estimate * 0.4)), due_date: "" },
                      ])
                    }
                  >
                    Use 40 / 40 / 20
                  </Button>
                )}
              </div>
              {stages.length > 0 && (
                <span className={planned !== estimate ? "text-xs font-medium text-warning" : "text-xs text-muted-foreground"}>
                  Stages add up to {formatINR(planned)}
                  {planned !== estimate && ` (estimate ${formatINR(estimate)})`}
                </span>
              )}
            </div>
          </section>
          <InlineError error={generalError(save.error)} />
        </DialogBody>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onCancel}>
            Cancel
          </Button>
          <Button type="submit" disabled={save.isPending || !f.name.trim() || estimate <= 0}>
            {save.isPending ? "Saving…" : "Save project"}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  );
}

/** Record a payment to the contractor or a shop. */
export function ProjectPayDialog({ project, today, onDone }: { project: Project; today: string; onDone: () => void }) {
  const { householdId } = useHousehold();
  const s = project.summary!;
  const methods = useQuery({ queryKey: moneyKeys.methods(householdId), queryFn: () => moneyApi.paymentMethods(householdId) }).data ?? [];
  const people = useQuery({ queryKey: keys.people(householdId), queryFn: () => householdApi.people(householdId) }).data ?? [];
  const nextStage = s.milestones.find((m) => m.status !== "PAID");
  const [f, setF] = useState({
    amount: nextStage ? String(Number(nextStage.planned_amount) - Number(nextStage.paid)) : "",
    txn_date: today,
    cost_line_id: "",
    milestone_id: nextStage?.id ?? "",
    payment_method_id: "",
    paid_by_person_id: "",
    description: "",
    reference_no: "",
  });
  const set = (patch: Partial<typeof f>) => setF({ ...f, ...patch });
  const pay = useProjectMutation(
    () =>
      projectApi.pay(householdId, project.id, {
        ...f,
        cost_line_id: f.cost_line_id || null,
        milestone_id: f.milestone_id || null,
        payment_method_id: f.payment_method_id || null,
        paid_by_person_id: f.paid_by_person_id || null,
      }),
    onDone,
  );
  const err = fieldErrorOf(pay.error);
  const after = Number(s.actual) + Number(f.amount || 0);
  return (
    <DialogContent>
      <form className="flex min-h-0 flex-1 flex-col" onSubmit={(e) => { e.preventDefault(); pay.mutate(undefined); }}>
        <DialogHeader>
          <DialogTitle>Record a payment</DialogTitle>
          <DialogDescription>
            {project.name}. Saved as an expense under {project.category}.
          </DialogDescription>
        </DialogHeader>
        <DialogBody className="flex flex-col gap-4">
          <FormGrid>
            <FormField id="pp-amount" label="Amount (₹)" error={err("amount")}>
              <Input id="pp-amount" required inputMode="decimal" value={f.amount} onChange={(e) => set({ amount: money(e.target.value) })} />
            </FormField>
            <FormField id="pp-date" label="Paid on" error={err("txn_date")}>
              <Input id="pp-date" type="date" required max={today} value={f.txn_date} onChange={(e) => set({ txn_date: e.target.value })} />
            </FormField>
            {s.cost_lines.length > 0 && (
              <FormField id="pp-line" label="For" optional error={err("cost_line_id")}>
                <NativeSelect id="pp-line" value={f.cost_line_id} onChange={(e) => set({ cost_line_id: e.target.value })}>
                  <option value="">Not split</option>
                  {s.cost_lines.map((l) => (
                    <option key={l.id} value={l.id}>
                      {lineTypeLabel(l.line_type)}: {l.description}
                    </option>
                  ))}
                </NativeSelect>
              </FormField>
            )}
            {s.milestones.length > 0 && (
              <FormField id="pp-stage" label="Payment stage" optional error={err("milestone_id")}>
                <NativeSelect id="pp-stage" value={f.milestone_id} onChange={(e) => set({ milestone_id: e.target.value })}>
                  <option value="">None</option>
                  {s.milestones.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.name} ({formatINR(m.paid)} of {formatINR(m.planned_amount)} paid)
                    </option>
                  ))}
                </NativeSelect>
              </FormField>
            )}
            <FormField id="pp-method" label="Paid from" optional>
              <NativeSelect id="pp-method" value={f.payment_method_id} onChange={(e) => set({ payment_method_id: e.target.value })}>
                <option value="">Not set</option>
                {methods.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.label}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField id="pp-person" label="Paid by" optional>
              <NativeSelect id="pp-person" value={f.paid_by_person_id} onChange={(e) => set({ paid_by_person_id: e.target.value })}>
                <option value="">Family</option>
                {people.filter((p) => p.is_active).map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField id="pp-ref" label="UPI / UTR reference" optional>
              <Input id="pp-ref" autoComplete="off" value={f.reference_no} onChange={(e) => set({ reference_no: e.target.value })} />
            </FormField>
            <FormField id="pp-note" label="Note" optional className="col-span-full">
              <Input id="pp-note" placeholder="Cement and chemicals from Gupta Traders" value={f.description} onChange={(e) => set({ description: e.target.value })} />
            </FormField>
          </FormGrid>
          {Number(f.amount) > 0 && (
            <p className={after > Number(s.estimate) ? "text-sm font-medium text-destructive" : "text-sm text-muted-foreground"}>
              After this, {formatINR(after, { whole: true })} of the {formatINR(s.estimate, { whole: true })} estimate is spent
              {after > Number(s.estimate) && `: ${formatINR(after - Number(s.estimate), { whole: true })} over`}.
            </p>
          )}
          <InlineError error={generalError(pay.error)} />
        </DialogBody>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onDone}>
            Cancel
          </Button>
          <Button type="submit" disabled={pay.isPending}>
            {pay.isPending ? "Saving…" : "Save payment"}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  );
}

/** Name, contractor, dates, total estimate and status. */
export function EditProjectDialog({ project, onDone }: { project: Project; onDone: () => void }) {
  const { householdId } = useHousehold();
  const contractors = useContractors();
  const [f, setF] = useState({
    name: project.name,
    project_type: project.project_type,
    contractor_id: project.contractor_id ?? "",
    estimated_budget: project.estimated_budget ?? "",
    start_date: project.start_date ?? "",
    end_date: project.end_date ?? "",
    status: project.status,
    notes: project.notes,
  });
  const set = (patch: Partial<typeof f>) => setF({ ...f, ...patch });
  const save = useProjectMutation(
    () =>
      projectApi.update(householdId, project.id, {
        ...f,
        contractor_id: f.contractor_id || null,
        estimated_budget: f.estimated_budget || null,
        start_date: f.start_date || null,
        end_date: f.end_date || null,
        version: project.version,
      }),
    onDone,
  );
  const err = fieldErrorOf(save.error);
  return (
    <DialogContent>
      <form className="flex min-h-0 flex-1 flex-col" onSubmit={(e) => { e.preventDefault(); save.mutate(undefined); }}>
        <DialogHeader>
          <DialogTitle>Edit project</DialogTitle>
        </DialogHeader>
        <DialogBody className="flex flex-col gap-4">
          <FormGrid>
            <FormField id="ep-name" label="Name" error={err("name")} className="col-span-full">
              <Input id="ep-name" required value={f.name} onChange={(e) => set({ name: e.target.value })} />
            </FormField>
            <FormField id="ep-status" label="Status">
              <NativeSelect id="ep-status" value={f.status} onChange={(e) => set({ status: e.target.value as ProjectStatus })}>
                {STATUSES.map((s) => (
                  <option key={s.value} value={s.value}>
                    {s.label}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField id="ep-type" label="Type of work">
              <NativeSelect id="ep-type" value={f.project_type} onChange={(e) => set({ project_type: e.target.value as ProjectType })}>
                {PROJECT_TYPES.map((t) => (
                  <option key={t.value} value={t.value}>
                    {t.label}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField id="ep-contractor" label="Contractor" optional>
              <NativeSelect id="ep-contractor" value={f.contractor_id} onChange={(e) => set({ contractor_id: e.target.value })}>
                <option value="">None</option>
                {contractors.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField
              id="ep-total"
              label="Total estimate (₹)"
              optional
              error={err("estimated_budget")}
              hint={project.summary && Number(project.summary.cost_lines_total) > 0 ? `Leave empty to use the lines (${formatINR(project.summary.cost_lines_total)}).` : undefined}
            >
              <Input id="ep-total" inputMode="decimal" value={f.estimated_budget} onChange={(e) => set({ estimated_budget: money(e.target.value) })} />
            </FormField>
            <FormField id="ep-start" label="Started" optional>
              <Input id="ep-start" type="date" value={f.start_date} onChange={(e) => set({ start_date: e.target.value })} />
            </FormField>
            <FormField id="ep-end" label="Finished" optional error={err("end_date")}>
              <Input id="ep-end" type="date" value={f.end_date} onChange={(e) => set({ end_date: e.target.value })} />
            </FormField>
            <FormField id="ep-notes" label="Notes" optional className="col-span-full">
              <Input id="ep-notes" value={f.notes} onChange={(e) => set({ notes: e.target.value })} />
            </FormField>
          </FormGrid>
          <InlineError error={generalError(save.error)} />
        </DialogBody>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onDone}>
            Cancel
          </Button>
          <Button type="submit" disabled={save.isPending}>
            {save.isPending ? "Saving…" : "Save"}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  );
}

/** Add one estimate line or one payment stage to an existing project. */
export function AddItemDialog({ project, kind, onDone }: { project: Project; kind: "line" | "stage"; onDone: () => void }) {
  const { householdId } = useHousehold();
  const [f, setF] = useState({ line_type: "MATERIAL" as CostLineType, name: "", amount: "", due_date: "" });
  const set = (patch: Partial<typeof f>) => setF({ ...f, ...patch });
  const save = useProjectMutation(
    () =>
      kind === "line"
        ? projectApi.addLine(householdId, project.id, { line_type: f.line_type, description: f.name, estimated_amount: f.amount })
        : projectApi.addMilestone(householdId, project.id, { name: f.name, planned_amount: f.amount, due_date: f.due_date || null }),
    onDone,
  );
  const err = fieldErrorOf(save.error);
  return (
    <DialogContent size="sm">
      <form className="flex min-h-0 flex-1 flex-col" onSubmit={(e) => { e.preventDefault(); save.mutate(undefined); }}>
        <DialogHeader>
          <DialogTitle>{kind === "line" ? "Add an estimate line" : "Add a payment stage"}</DialogTitle>
        </DialogHeader>
        <DialogBody className="flex flex-col gap-4">
          {kind === "line" && (
            <FormField id="ai-type" label="Type">
              <NativeSelect id="ai-type" value={f.line_type} onChange={(e) => set({ line_type: e.target.value as CostLineType })}>
                {LINE_TYPES.map((t) => (
                  <option key={t.value} value={t.value}>
                    {t.label}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
          )}
          <FormField id="ai-name" label={kind === "line" ? "What for" : "Stage"} error={err(kind === "line" ? "description" : "name")}>
            <Input id="ai-name" required value={f.name} onChange={(e) => set({ name: e.target.value })} />
          </FormField>
          <FormField id="ai-amount" label="Amount (₹)" error={err(kind === "line" ? "estimated_amount" : "planned_amount")}>
            <Input id="ai-amount" required inputMode="decimal" value={f.amount} onChange={(e) => set({ amount: money(e.target.value) })} />
          </FormField>
          {kind === "stage" && (
            <FormField id="ai-due" label="Due" optional>
              <Input id="ai-due" type="date" value={f.due_date} onChange={(e) => set({ due_date: e.target.value })} />
            </FormField>
          )}
          <InlineError error={generalError(save.error)} />
        </DialogBody>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onDone}>
            Cancel
          </Button>
          <Button type="submit" disabled={save.isPending}>
            {save.isPending ? "Saving…" : "Add"}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  );
}

