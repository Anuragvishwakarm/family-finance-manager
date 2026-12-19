"use client";

/**
 * Family people: relatives who may never log in (grandparents, a son in Pune).
 * Later they can be chosen as "Paid by" or as a family support sender.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { HeartHandshake, MapPin, Pencil, Phone, Plus } from "lucide-react";
import { useState } from "react";

import { DataTable } from "@/components/data-table";
import { InlineError } from "@/components/error-text";
import { FormField, FormGrid } from "@/components/form-field";
import { PageHeader } from "@/components/layout/page-header";
import { EmptyState, ErrorState, ListSkeleton } from "@/components/states";
import { Avatar } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogBody,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/select";
import { householdApi, type FamilyPerson } from "@/lib/api";
import { keys, useHousehold } from "@/lib/household";

const EMPTY = { name: "", relationship: "", city: "", phone: "", member_id: "" };

export default function PeoplePage() {
  const { householdId, can } = useHousehold();
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState<FamilyPerson | "new" | null>(null);
  const people = useQuery({ queryKey: keys.people(householdId), queryFn: () => householdApi.people(householdId) });
  const done = () => {
    setEditing(null);
    queryClient.invalidateQueries({ queryKey: keys.people(householdId) });
  };
  const manage = can("people.manage");

  const editButton = (p: FamilyPerson) =>
    manage && (
      <Button size="sm" variant="outline" onClick={() => setEditing(p)} aria-label={`Edit ${p.name}`}>
        <Pencil aria-hidden /> Edit
      </Button>
    );
  const status = (p: FamilyPerson) =>
    p.is_active ? <Badge variant="success">Shown</Badge> : <Badge variant="muted">Hidden</Badge>;
  const login = (p: FamilyPerson) =>
    p.member_name ? <Badge variant="info">{p.member_name}</Badge> : <span className="text-subtle-foreground">No login</span>;

  return (
    <>
      <PageHeader
        title="Family people"
        description="Relatives who don't need a login. You can pick them later as who paid or who sent money."
        actions={
          manage && (
            <Button onClick={() => setEditing("new")}>
              <Plus aria-hidden /> Add person
            </Button>
          )
        }
      />

      <Card className="overflow-hidden">
        {people.isPending ? (
          <ListSkeleton />
        ) : people.isError ? (
          <div className="p-4 sm:p-5">
            <ErrorState error={people.error} onRetry={() => people.refetch()} />
          </div>
        ) : people.data.length === 0 ? (
          <EmptyState
            icon={HeartHandshake}
            title="No one yet"
            description="Add parents, grandparents or children who live elsewhere."
            action={
              manage && (
                <Button onClick={() => setEditing("new")}>
                  <Plus aria-hidden /> Add person
                </Button>
              )
            }
          />
        ) : (
          <DataTable
            caption="Family people"
            rows={people.data}
            rowKey={(p) => p.id}
            columns={[
              {
                key: "name",
                header: "Name",
                cell: (p) => (
                  <span className="flex min-w-0 items-center gap-3">
                    <Avatar name={p.name} />
                    <span className="min-w-0">
                      <span className="block truncate font-semibold">{p.name}</span>
                      <span className="block truncate text-xs text-muted-foreground">{p.relationship || "—"}</span>
                    </span>
                  </span>
                ),
              },
              { key: "city", header: "City", cell: (p) => p.city || <span className="text-subtle-foreground">—</span> },
              {
                key: "phone",
                header: "Phone",
                hideBelow: "md",
                cell: (p) => <span className="whitespace-nowrap">{p.phone || <span className="text-subtle-foreground">—</span>}</span>,
              },
              { key: "login", header: "Login", hideBelow: "lg", cell: login },
              { key: "status", header: "In lists", cell: status },
              { key: "edit", header: <span className="sr-only">Actions</span>, align: "right", cell: editButton },
            ]}
            mobileRow={(p) => (
              <div className="flex items-start gap-3">
                <Avatar name={p.name} />
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                    <span className="truncate text-sm font-semibold">{p.name}</span>
                    {!p.is_active && <Badge variant="muted">Hidden</Badge>}
                  </div>
                  {p.relationship && <div className="text-xs text-muted-foreground">{p.relationship}</div>}
                  <div className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-xs text-muted-foreground">
                    {p.city && (
                      <span className="flex items-center gap-1">
                        <MapPin className="size-3.5" aria-hidden /> {p.city}
                      </span>
                    )}
                    {p.phone && (
                      <span className="flex items-center gap-1">
                        <Phone className="size-3.5" aria-hidden /> {p.phone}
                      </span>
                    )}
                    {p.member_name && <span>Has a login ({p.member_name})</span>}
                  </div>
                </div>
                {editButton(p)}
              </div>
            )}
          />
        )}
      </Card>

      <Dialog open={editing !== null} onOpenChange={(open) => !open && setEditing(null)}>
        {editing && (
          <PersonForm
            key={editing === "new" ? "new" : editing.id}
            householdId={householdId}
            person={editing === "new" ? null : editing}
            onDone={done}
          />
        )}
      </Dialog>
    </>
  );
}

function PersonForm({
  householdId,
  person,
  onDone,
}: {
  householdId: string;
  person: FamilyPerson | null;
  onDone: () => void;
}) {
  const { can } = useHousehold();
  const members = useQuery({
    queryKey: keys.members(householdId),
    queryFn: () => householdApi.members(householdId),
    enabled: can("member.view"),
  });
  const [form, setForm] = useState({
    ...EMPTY,
    ...(person && {
      name: person.name,
      relationship: person.relationship,
      city: person.city,
      phone: person.phone,
      member_id: person.member_id ?? "",
    }),
  });
  const [active, setActive] = useState(person?.is_active ?? true);
  const save = useMutation({
    mutationFn: () => {
      const body = { ...form, member_id: form.member_id || null, is_active: active };
      return person ? householdApi.updatePerson(householdId, person.id, body) : householdApi.addPerson(householdId, body);
    },
    onSuccess: onDone,
  });
  const field = (key: keyof typeof EMPTY, label: string, placeholder = "", extra: Partial<React.ComponentProps<"input">> = {}) => (
    <FormField id={`person-${key}`} label={label} optional={key !== "name"}>
      <Input
        id={`person-${key}`}
        placeholder={placeholder}
        value={form[key]}
        required={key === "name"}
        onChange={(e) => setForm({ ...form, [key]: e.target.value })}
        {...extra}
      />
    </FormField>
  );

  return (
    <DialogContent>
      <form
        className="flex min-h-0 flex-1 flex-col"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate();
        }}
      >
        <DialogHeader>
          <DialogTitle>{person ? `Edit ${person.name}` : "Add a family person"}</DialogTitle>
          <DialogDescription>Someone in the family who doesn&apos;t log in, like a parent or grandparent.</DialogDescription>
        </DialogHeader>
        <DialogBody className="flex flex-col gap-4">
          <FormGrid>
            {field("name", "Name", "Kamla")}
            {field("relationship", "Relationship", "Grandmother")}
            {field("city", "City", "Jaipur")}
            {field("phone", "Phone", "+91 98765 43210", { type: "tel", inputMode: "tel", autoComplete: "off" })}
            {members.data && (
              <FormField id="person-member" label="Also has a login as" className="col-span-full">
                <NativeSelect
                  id="person-member"
                  value={form.member_id}
                  onChange={(e) => setForm({ ...form, member_id: e.target.value })}
                >
                  <option value="">No login</option>
                  {members.data.results.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.full_name}
                    </option>
                  ))}
                </NativeSelect>
              </FormField>
            )}
          </FormGrid>
          {person && (
            <Checkbox
              id="person-active"
              checked={active}
              onChange={(e) => setActive(e.target.checked)}
              label="Show in lists"
            />
          )}
          <InlineError error={save.error} />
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
