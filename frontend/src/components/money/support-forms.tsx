"use client";

/**
 * Family support forms (design W10–W12): record money received from or sent to
 * family, confirm it arrived (fully or in parts), and keep the list of people.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDownLeft, ArrowUpRight, Repeat2, Undo2, type LucideIcon } from "lucide-react";
import { useState } from "react";

import { ConfirmDialog } from "@/components/confirm-dialog";
import { InlineError } from "@/components/error-text";
import { FormField, FormGrid } from "@/components/form-field";
import { fieldErrorOf, generalError } from "@/components/money/project-forms";
import { Segmented } from "@/components/money/segmented";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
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
  householdApi,
  supportApi,
  type Contributor,
  type Relationship,
  type Transfer,
  type TransferDirection,
  type TransferMethod,
  type TransferPurpose,
  type TransferStatus,
} from "@/lib/api";
import { keys, useHousehold } from "@/lib/household";
import { formatINR, monthLabel, moneyKeys, shortDate } from "@/lib/money";
import { cn } from "@/lib/utils";

const money = (v: string) => v.replace(/[^\d.]/g, "");

export const RELATIONSHIPS: { value: Relationship; label: string }[] = [
  { value: "FATHER", label: "Father" },
  { value: "MOTHER", label: "Mother" },
  { value: "SPOUSE", label: "Spouse" },
  { value: "SON", label: "Son" },
  { value: "DAUGHTER", label: "Daughter" },
  { value: "BROTHER", label: "Brother" },
  { value: "SISTER", label: "Sister" },
  { value: "OTHER", label: "Other" },
];

const METHODS: { value: TransferMethod; label: string }[] = [
  { value: "UPI", label: "UPI" },
  { value: "NEFT", label: "NEFT" },
  { value: "IMPS", label: "IMPS" },
  { value: "BANK_TRANSFER", label: "Bank transfer" },
  { value: "CASH", label: "Cash" },
];

const PURPOSES: { value: TransferPurpose; label: string }[] = [
  { value: "HOUSEHOLD_EXPENSES", label: "Household expenses" },
  { value: "RATION", label: "Ration" },
  { value: "BILLS", label: "Bills" },
  { value: "MEDICAL", label: "Medical" },
  { value: "EDUCATION", label: "Education" },
  { value: "FAMILY_SUPPORT", label: "Family support" },
  { value: "OTHER", label: "Other" },
];

export const DIRECTIONS: Record<TransferDirection, { label: string; short: string; icon: LucideIcon; tone: string }> = {
  INBOUND: { label: "Money we received", short: "Received", icon: ArrowDownLeft, tone: "bg-success-soft text-success" },
  OUTBOUND: { label: "Money we sent", short: "Sent", icon: ArrowUpRight, tone: "bg-warning-soft text-warning" },
  INTERNAL: { label: "Within our family here", short: "Within family", icon: Repeat2, tone: "bg-info-soft text-info" },
};

export function DirectionIcon({ direction }: { direction: TransferDirection }) {
  const d = DIRECTIONS[direction];
  return (
    <span className={cn("flex size-9 shrink-0 items-center justify-center rounded-md", d.tone)} aria-hidden>
      <d.icon className="size-[18px]" />
    </span>
  );
}

export function TransferStatusBadge({ t }: { t: Pick<Transfer, "status" | "direction" | "pending"> }) {
  const map: Record<TransferStatus, { label: string; variant: "success" | "warning" | "info" | "muted" | "danger" }> = {
    PENDING: { label: "Not sent yet", variant: "muted" },
    SENT: { label: t.direction === "INBOUND" ? "On its way" : "Sent", variant: t.direction === "INBOUND" ? "warning" : "info" },
    PARTIALLY_RECEIVED: { label: `${formatINR(t.pending)} still to come`, variant: "warning" },
    RECEIVED: { label: t.direction === "INTERNAL" ? "Done" : "Received", variant: "success" },
    CANCELLED: { label: "Cancelled", variant: "danger" },
  };
  const s = map[t.status];
  return <Badge variant={s.variant}>{s.label}</Badge>;
}

function useSupportMutation<T, R = unknown>(fn: (input: T) => Promise<R>, onDone?: (r: R) => void) {
  const { householdId } = useHousehold();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: (r) => {
      queryClient.invalidateQueries({ queryKey: moneyKeys.all(householdId) });
      onDone?.(r);
    },
  });
}

export function useContributors() {
  const { householdId } = useHousehold();
  return useQuery({ queryKey: moneyKeys.contributors(householdId), queryFn: () => supportApi.contributors(householdId) });
}

/** Record a transfer. Inbound money only counts once someone confirms it arrived. */
export function TransferDialog({ today, onDone }: { today: string; onDone: () => void }) {
  const { householdId } = useHousehold();
  const people = (useContributors().data ?? []).filter((c) => c.is_active);
  const [adding, setAdding] = useState<"sender" | "receiver" | null>(null);
  const [f, setF] = useState({
    direction: "INBOUND" as TransferDirection,
    sender_id: "",
    receiver_id: "",
    amount: "",
    transfer_date: today,
    month: today.slice(0, 7),
    method: "UPI" as TransferMethod,
    reference_id: "",
    purpose: "HOUSEHOLD_EXPENSES" as TransferPurpose,
    note: "",
    arrived: true,
    received_on: today,
    planned: false,
  });
  const set = (patch: Partial<typeof f>) => setF({ ...f, ...patch });
  const save = useSupportMutation(
    () =>
      supportApi.create(householdId, {
        direction: f.direction,
        sender_id: f.sender_id,
        receiver_id: f.receiver_id,
        amount: f.amount,
        transfer_date: f.transfer_date,
        applicable_month: `${f.month}-01`,
        method: f.method,
        reference_id: f.reference_id,
        purpose: f.purpose,
        note: f.note,
        ...(f.direction === "INBOUND" && f.arrived ? { received_on: f.received_on } : {}),
        ...(f.direction === "OUTBOUND" ? { status: f.planned ? "PENDING" : "SENT" } : {}),
      }),
    onDone,
  );
  const err = fieldErrorOf(save.error);
  const words =
    f.direction === "INBOUND"
      ? "Counted when it reaches your account, on the date it arrives. It is not income, but it adds to your savings."
      : f.direction === "OUTBOUND"
        ? "Counted on the date you send it. It is not an expense and not part of your budget, but it reduces your savings."
        : "Moving money between people in this household, such as a monthly amount to your spouse. Not counted anywhere, because the family's money did not change.";

  const personSelect = (role: "sender" | "receiver") => {
    const id = role === "sender" ? "tr-from" : "tr-to";
    const value = role === "sender" ? f.sender_id : f.receiver_id;
    return (
      <FormField id={id} label={role === "sender" ? "From" : "To"} error={err(`${role}_id`)}>
        <NativeSelect
          id={id}
          required
          value={value}
          onChange={(e) => {
            if (e.target.value === "__new__") return setAdding(role);
            set(role === "sender" ? { sender_id: e.target.value } : { receiver_id: e.target.value });
          }}
        >
          <option value="">Choose a person</option>
          {people.map((p) => (
            <option key={p.id} value={p.id}>
              {p.label}
            </option>
          ))}
          <option value="__new__">+ Add a person</option>
        </NativeSelect>
      </FormField>
    );
  };

  return (
    <DialogContent size="lg">
      <form className="flex min-h-0 flex-1 flex-col" onSubmit={(e) => { e.preventDefault(); save.mutate(undefined); }}>
        <DialogHeader>
          <DialogTitle>Record family money</DialogTitle>
          <DialogDescription>{words}</DialogDescription>
        </DialogHeader>
        <DialogBody className="flex flex-col gap-5">
          <Segmented
            label="Which way"
            value={f.direction}
            onChange={(direction) => set({ direction })}
            options={(Object.keys(DIRECTIONS) as TransferDirection[]).map((d) => ({ value: d, label: DIRECTIONS[d].label }))}
            className="w-full"
          />
          {adding ? (
            <AddPersonInline
              onCancel={() => setAdding(null)}
              onAdded={(c) => {
                set(adding === "sender" ? { sender_id: c.id } : { receiver_id: c.id });
                setAdding(null);
              }}
            />
          ) : (
            <FormGrid>
              {personSelect("sender")}
              {personSelect("receiver")}
            </FormGrid>
          )}
          <FormGrid>
            <FormField id="tr-amount" label="Amount (₹)" error={err("amount")}>
              <Input id="tr-amount" required inputMode="decimal" value={f.amount} onChange={(e) => set({ amount: money(e.target.value) })} />
            </FormField>
            <FormField id="tr-date" label={f.direction === "OUTBOUND" && f.planned ? "Plan to send on" : "Sent on"} error={err("transfer_date")}>
              <Input
                id="tr-date"
                type="date"
                required
                max={f.direction === "OUTBOUND" && f.planned ? undefined : today}
                value={f.transfer_date}
                onChange={(e) => set({ transfer_date: e.target.value, month: e.target.value.slice(0, 7) || f.month })}
              />
            </FormField>
            <FormField id="tr-month" label="For the month of" hint="Money sent on 31 March for April belongs to April in reports." error={err("applicable_month")}>
              <Input id="tr-month" type="month" required value={f.month} onChange={(e) => set({ month: e.target.value })} />
            </FormField>
            <FormField id="tr-method" label="How">
              <NativeSelect id="tr-method" value={f.method} onChange={(e) => set({ method: e.target.value as TransferMethod })}>
                {METHODS.map((m) => (
                  <option key={m.value} value={m.value}>
                    {m.label}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            {f.method !== "CASH" && (
              <FormField id="tr-ref" label="UPI / UTR reference" optional hint="Stops the same transfer being added twice." error={err("reference_id")}>
                <Input id="tr-ref" autoComplete="off" value={f.reference_id} onChange={(e) => set({ reference_id: e.target.value })} />
              </FormField>
            )}
            <FormField id="tr-purpose" label="Purpose">
              <NativeSelect id="tr-purpose" value={f.purpose} onChange={(e) => set({ purpose: e.target.value as TransferPurpose })}>
                {PURPOSES.map((p) => (
                  <option key={p.value} value={p.value}>
                    {p.label}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField id="tr-note" label="Note" optional className="col-span-full">
              <Input id="tr-note" value={f.note} onChange={(e) => set({ note: e.target.value })} />
            </FormField>
          </FormGrid>
          {f.direction === "INBOUND" && (
            <div className="flex flex-col gap-3 rounded-md border p-4">
              <Checkbox id="tr-arrived" checked={f.arrived} onChange={(e) => set({ arrived: e.target.checked })} label="It has already reached our account" />
              {f.arrived ? (
                <FormField id="tr-recv" label="Reached on" error={err("received_on")} className="max-w-60">
                  <Input id="tr-recv" type="date" min={f.transfer_date} max={today} value={f.received_on} onChange={(e) => set({ received_on: e.target.value })} />
                </FormField>
              ) : (
                <p className="text-xs text-muted-foreground">We will show it as &ldquo;on its way&rdquo; and remind you to confirm when it arrives.</p>
              )}
            </div>
          )}
          {f.direction === "OUTBOUND" && (
            <Checkbox id="tr-planned" checked={f.planned} onChange={(e) => set({ planned: e.target.checked })} label="Not sent yet, this is a plan" />
          )}
          <InlineError error={generalError(save.error)} />
        </DialogBody>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onDone}>
            Cancel
          </Button>
          <Button type="submit" disabled={save.isPending || !!adding || !f.sender_id || !f.receiver_id}>
            {save.isPending ? "Saving…" : "Save"}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  );
}

function AddPersonInline({ onAdded, onCancel }: { onAdded: (c: Contributor) => void; onCancel: () => void }) {
  const { householdId } = useHousehold();
  const [f, setF] = useState({ name: "", relationship: "SON" as Relationship, city: "" });
  const add = useSupportMutation(() => supportApi.addContributor(householdId, f), onAdded);
  const err = fieldErrorOf(add.error);
  return (
    <section className="flex flex-col gap-3 rounded-md border bg-muted/40 p-4">
      <h3 className="text-sm font-semibold">Add a person</h3>
      <FormGrid>
        <FormField id="np-name" label="Name" error={err("name")}>
          <Input id="np-name" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
        </FormField>
        <FormField id="np-rel" label="Relationship">
          <NativeSelect id="np-rel" value={f.relationship} onChange={(e) => setF({ ...f, relationship: e.target.value as Relationship })}>
            {RELATIONSHIPS.map((r) => (
              <option key={r.value} value={r.value}>
                {r.label}
              </option>
            ))}
          </NativeSelect>
        </FormField>
        <FormField id="np-city" label="City" optional>
          <Input id="np-city" value={f.city} onChange={(e) => setF({ ...f, city: e.target.value })} />
        </FormField>
      </FormGrid>
      <InlineError error={generalError(add.error)} />
      <div className="flex flex-wrap justify-end gap-2">
        <Button type="button" variant="outline" size="sm" onClick={onCancel}>
          Back
        </Button>
        <Button type="button" size="sm" disabled={!f.name.trim() || add.isPending} onClick={() => add.mutate(undefined)}>
          {add.isPending ? "Adding…" : "Add person"}
        </Button>
      </div>
    </section>
  );
}

/** One transfer: what happened, receipts, and the next step (confirm, send, cancel). */
export function TransferDetailDialog({ transfer, today, onDone }: { transfer: Transfer; today: string; onDone: () => void }) {
  const { householdId, can } = useHousehold();
  const t = transfer;
  const [f, setF] = useState({ received_date: today, amount: t.pending, sent_on: today });
  const receive = useSupportMutation(() => supportApi.receive(householdId, t.id, { received_date: f.received_date, amount: f.amount }), onDone);
  const markSent = useSupportMutation(() => supportApi.markSent(householdId, t.id, f.sent_on), onDone);
  const cancel = useSupportMutation(() => supportApi.cancel(householdId, t.id), onDone);
  const voidReceipt = useSupportMutation((rid: string) => supportApi.voidReceipt(householdId, t.id, rid));
  const err = fieldErrorOf(receive.error);
  const open = t.status === "SENT" || t.status === "PARTIALLY_RECEIVED";
  const canConfirm = can("support.confirm") && open && t.direction !== "INTERNAL";
  const hasMoney = t.receipts.some((r) => !r.is_void) && t.direction === "INBOUND";
  const canCancel = can("support.manage") && t.status !== "CANCELLED" && !hasMoney && t.direction !== "INTERNAL";
  const d = DIRECTIONS[t.direction];

  return (
    <DialogContent>
      <DialogHeader>
        <DialogTitle>
          {formatINR(t.amount)} {t.direction === "INBOUND" ? "from" : "to"} {t.direction === "INBOUND" ? t.sender.name : t.receiver.name}
        </DialogTitle>
        <DialogDescription>
          {d.label}. {t.sender.name} → {t.receiver.name}, {t.method_label}
          {t.reference_id && ` ${t.reference_id}`}.
        </DialogDescription>
      </DialogHeader>
      <DialogBody className="flex flex-col gap-4">
        <dl className="grid grid-cols-2 gap-x-4 gap-y-3 rounded-md bg-muted p-3 text-sm">
          <div>
            <dt className="text-muted-foreground">Status</dt>
            <dd className="mt-0.5">
              <TransferStatusBadge t={t} />
            </dd>
          </div>
          <div>
            <dt className="text-muted-foreground">{t.status === "PENDING" ? "Plan to send" : "Sent on"}</dt>
            <dd className="font-medium">{shortDate(t.transfer_date)}</dd>
          </div>
          <div>
            <dt className="text-muted-foreground">For</dt>
            <dd className="font-medium">{monthLabel(t.applicable_month)}</dd>
          </div>
          <div>
            <dt className="text-muted-foreground">Purpose</dt>
            <dd className="font-medium">{t.purpose_label}</dd>
          </div>
          {t.direction === "INBOUND" && (
            <div className="col-span-2">
              <dt className="text-muted-foreground">Received</dt>
              <dd className="font-medium tabular-nums">
                {formatINR(t.amount_received)} of {formatINR(t.amount)}
              </dd>
            </div>
          )}
          {t.note && (
            <div className="col-span-2">
              <dt className="text-muted-foreground">Note</dt>
              <dd>{t.note}</dd>
            </div>
          )}
        </dl>

        {t.receipts.length > 0 && (
          <section>
            <h3 className="mb-2 text-sm font-semibold">{t.direction === "INBOUND" ? "Money arrived" : "Confirmed received"}</h3>
            <ul className="divide-y rounded-md border text-sm">
              {t.receipts.map((r) => (
                <li key={r.id} className="flex items-center justify-between gap-3 px-3 py-2">
                  <span className={r.is_void ? "text-subtle-foreground line-through" : ""}>
                    {shortDate(r.received_date)} · <span className="tabular-nums">{formatINR(r.amount)}</span>
                    {r.created_by_name && <span className="text-xs text-muted-foreground"> · by {r.created_by_name}</span>}
                  </span>
                  {r.is_void ? (
                    <Badge variant="danger">Undone</Badge>
                  ) : (
                    can("support.confirm") &&
                    t.status !== "CANCELLED" && (
                      <ConfirmDialog
                        trigger={
                          <Button size="sm" variant="ghost" aria-label={`Undo ${formatINR(r.amount)} received`}>
                            <Undo2 aria-hidden />
                          </Button>
                        }
                        title="Undo this confirmation?"
                        description={`${formatINR(r.amount)} on ${shortDate(r.received_date)}. It is taken out of your cash flow and the transfer shows as still to come.`}
                        confirmLabel="Undo"
                        pendingLabel="Undoing…"
                        isPending={voidReceipt.isPending}
                        error={voidReceipt.error}
                        onConfirm={() => voidReceipt.mutate(r.id)}
                      />
                    )
                  )}
                </li>
              ))}
            </ul>
          </section>
        )}

        {canConfirm && (
          <section className="flex flex-col gap-3 rounded-md border p-4">
            <h3 className="text-sm font-semibold">{t.direction === "INBOUND" ? "Confirm the money arrived" : "They got it"}</h3>
            <FormGrid>
              <FormField id="rc-date" label="On" error={err("received_date")}>
                <Input id="rc-date" type="date" min={t.transfer_date} max={today} value={f.received_date} onChange={(e) => setF({ ...f, received_date: e.target.value })} />
              </FormField>
              <FormField id="rc-amount" label="Amount (₹)" hint={`Up to ${formatINR(t.pending || t.amount)}. Less if only part arrived.`} error={err("amount")}>
                <Input id="rc-amount" inputMode="decimal" value={f.amount} onChange={(e) => setF({ ...f, amount: money(e.target.value) })} />
              </FormField>
            </FormGrid>
            <InlineError error={generalError(receive.error)} />
            <Button className="self-end" disabled={receive.isPending} onClick={() => receive.mutate(undefined)}>
              {receive.isPending ? "Saving…" : t.direction === "INBOUND" ? "Confirm received" : "Mark as received"}
            </Button>
          </section>
        )}

        {t.status === "PENDING" && can("support.add") && (
          <section className="flex flex-col gap-3 rounded-md border p-4">
            <h3 className="text-sm font-semibold">Sent it?</h3>
            <FormField id="ms-date" label="Sent on" className="max-w-60">
              <Input id="ms-date" type="date" max={today} value={f.sent_on} onChange={(e) => setF({ ...f, sent_on: e.target.value })} />
            </FormField>
            <InlineError error={markSent.error} />
            <Button className="self-end" disabled={markSent.isPending} onClick={() => markSent.mutate(undefined)}>
              {markSent.isPending ? "Saving…" : "Mark as sent"}
            </Button>
          </section>
        )}
      </DialogBody>
      <DialogFooter>
        {canCancel && (
          <ConfirmDialog
            trigger={
              <Button variant="ghost" className="text-destructive sm:mr-auto">
                Cancel transfer
              </Button>
            }
            title="Cancel this transfer?"
            description={
              t.direction === "OUTBOUND" && t.status !== "PENDING"
                ? "The money sent is taken out of your cash flow. Use this only if it was recorded by mistake or bounced."
                : "It will no longer show as expected."
            }
            confirmLabel="Cancel transfer"
            pendingLabel="Cancelling…"
            isPending={cancel.isPending}
            error={cancel.error}
            onConfirm={() => cancel.mutate(undefined)}
          />
        )}
        <Button variant="outline" onClick={onDone}>
          Close
        </Button>
      </DialogFooter>
    </DialogContent>
  );
}

/** The people money goes to or comes from. */
export function PeopleDialog({ onDone }: { onDone: () => void }) {
  const { householdId, can } = useHousehold();
  const list = useContributors();
  const members = useQuery({ queryKey: keys.people(householdId), queryFn: () => householdApi.people(householdId) }).data ?? [];
  const [f, setF] = useState({ name: "", relationship: "SON" as Relationship, city: "", family_person_id: "" });
  const add = useSupportMutation(
    () => supportApi.addContributor(householdId, { ...f, family_person_id: f.family_person_id || null }),
    () => setF({ name: "", relationship: "SON", city: "", family_person_id: "" }),
  );
  const toggle = useSupportMutation((c: Contributor) => supportApi.updateContributor(householdId, c.id, { is_active: !c.is_active }));
  const err = fieldErrorOf(add.error);
  return (
    <DialogContent size="lg">
      <DialogHeader>
        <DialogTitle>People</DialogTitle>
        <DialogDescription>
          Everyone who sends or receives family money, including yourselves. Link a person to your household&apos;s family people so their name
          shows on entries.
        </DialogDescription>
      </DialogHeader>
      <DialogBody className="flex flex-col gap-5">
        <ul className="divide-y rounded-md border text-sm">
          {(list.data ?? []).length === 0 && <li className="px-3 py-3 text-muted-foreground">No one yet.</li>}
          {(list.data ?? []).map((c) => (
            <li key={c.id} className="flex items-center justify-between gap-3 px-3 py-2.5">
              <span className="min-w-0">
                <span className={cn("block truncate font-medium", !c.is_active && "text-subtle-foreground")}>{c.name}</span>
                <span className="block truncate text-xs text-muted-foreground">
                  {c.relationship_label}
                  {c.city && ` · ${c.city}`}
                  {c.family_person_name && ` · linked to ${c.family_person_name}`}
                  {!c.is_active && " · archived"}
                </span>
              </span>
              {can("support.manage") && (
                <Button variant="ghost" size="sm" disabled={toggle.isPending} onClick={() => toggle.mutate(c)}>
                  {c.is_active ? "Archive" : "Restore"}
                </Button>
              )}
            </li>
          ))}
        </ul>
        {can("support.add") && (
          <form
            className="flex flex-col gap-3 rounded-md border p-4"
            onSubmit={(e) => {
              e.preventDefault();
              add.mutate(undefined);
            }}
          >
            <h3 className="text-sm font-semibold">Add a person</h3>
            <FormGrid>
              <FormField id="pp-name" label="Name" error={err("name")}>
                <Input id="pp-name" required value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
              </FormField>
              <FormField id="pp-rel" label="Relationship">
                <NativeSelect id="pp-rel" value={f.relationship} onChange={(e) => setF({ ...f, relationship: e.target.value as Relationship })}>
                  {RELATIONSHIPS.map((r) => (
                    <option key={r.value} value={r.value}>
                      {r.label}
                    </option>
                  ))}
                </NativeSelect>
              </FormField>
              <FormField id="pp-city" label="City" optional>
                <Input id="pp-city" value={f.city} onChange={(e) => setF({ ...f, city: e.target.value })} />
              </FormField>
              <FormField id="pp-link" label="Same as family person" optional>
                <NativeSelect id="pp-link" value={f.family_person_id} onChange={(e) => setF({ ...f, family_person_id: e.target.value })}>
                  <option value="">Not linked</option>
                  {members.filter((m) => m.is_active).map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.name}
                    </option>
                  ))}
                </NativeSelect>
              </FormField>
            </FormGrid>
            <InlineError error={generalError(add.error)} />
            <Button type="submit" className="self-end" disabled={add.isPending}>
              {add.isPending ? "Adding…" : "Add person"}
            </Button>
          </form>
        )}
      </DialogBody>
      <DialogFooter>
        <Button variant="outline" onClick={onDone}>
          Done
        </Button>
      </DialogFooter>
    </DialogContent>
  );
}
