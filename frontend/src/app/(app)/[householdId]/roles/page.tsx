"use client";

/**
 * Roles: bundles of permission switches. The three built-in roles can be
 * tuned (except Household Admin, which always has everything), and you can
 * add your own, for example "Cook" who may only add expenses.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Pencil, Plus, ShieldCheck } from "lucide-react";
import { useState } from "react";

import { DataTable } from "@/components/data-table";
import { InlineError } from "@/components/error-text";
import { FormField } from "@/components/form-field";
import { PageHeader } from "@/components/layout/page-header";
import { PermissionGroups } from "@/components/permission-groups";
import { EmptyState, ErrorState, ListSkeleton } from "@/components/states";
import { Badge, RoleBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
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
import { householdApi, type Role } from "@/lib/api";
import { keys, useHousehold } from "@/lib/household";

export default function RolesPage() {
  const { householdId } = useHousehold();
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState<Role | "new" | null>(null);
  const roles = useQuery({ queryKey: keys.roles(householdId), queryFn: () => householdApi.roles(householdId) });
  const done = () => {
    setEditing(null);
    queryClient.invalidateQueries({ queryKey: keys.roles(householdId) });
    queryClient.invalidateQueries({ queryKey: ["household", householdId] });
  };

  const summary = (role: Role) => (role.code === "admin" ? "Everything" : `${role.permissions.length} permissions`);
  const members = (role: Role) => `${role.member_count} ${role.member_count === 1 ? "member" : "members"}`;
  const editButton = (role: Role) =>
    role.editable && (
      <Button size="sm" variant="outline" onClick={() => setEditing(role)}>
        <Pencil aria-hidden /> Edit
      </Button>
    );

  return (
    <>
      <PageHeader
        title="Roles"
        description="A role is a set of permissions. Change one and everyone with that role is updated on their next action."
        actions={
          <Button onClick={() => setEditing("new")}>
            <Plus aria-hidden /> New role
          </Button>
        }
      />

      <Card className="overflow-hidden">
        {roles.isPending ? (
          <ListSkeleton rows={3} />
        ) : roles.isError ? (
          <div className="p-4 sm:p-5">
            <ErrorState error={roles.error} onRetry={() => roles.refetch()} />
          </div>
        ) : roles.data.length === 0 ? (
          <EmptyState icon={ShieldCheck} title="No roles" />
        ) : (
          <DataTable
            caption="Roles"
            rows={roles.data}
            rowKey={(r) => r.id}
            columns={[
              { key: "name", header: "Role", cell: (r) => <RoleBadge code={r.code} name={r.name} /> },
              { key: "members", header: "Members", cell: (r) => <span className="text-muted-foreground">{members(r)}</span> },
              { key: "perms", header: "Permissions", cell: (r) => <span className="text-muted-foreground">{summary(r)}</span> },
              {
                key: "type",
                header: "Type",
                hideBelow: "md",
                cell: (r) => (r.is_system ? <Badge variant="muted">Built-in</Badge> : <Badge variant="info">Custom</Badge>),
              },
              { key: "edit", header: <span className="sr-only">Actions</span>, align: "right", cell: editButton },
            ]}
            mobileRow={(r) => (
              <div className="flex items-center justify-between gap-3">
                <div className="min-w-0">
                  <RoleBadge code={r.code} name={r.name} />
                  <p className="mt-1.5 text-xs text-muted-foreground">
                    {members(r)} · {summary(r)}
                    {!r.is_system && " · custom"}
                  </p>
                </div>
                {editButton(r)}
              </div>
            )}
          />
        )}
      </Card>

      <Dialog open={editing !== null} onOpenChange={(open) => !open && setEditing(null)}>
        {editing && (
          <RoleEditor
            key={editing === "new" ? "new" : editing.id}
            householdId={householdId}
            role={editing === "new" ? null : editing}
            onDone={done}
          />
        )}
      </Dialog>
    </>
  );
}

function RoleEditor({ householdId, role, onDone }: { householdId: string; role: Role | null; onDone: () => void }) {
  const catalog = useQuery({ queryKey: ["permission-catalog"], queryFn: householdApi.permissionCatalog });
  const [name, setName] = useState(role?.name ?? "");
  const [chosen, setChosen] = useState<Set<string>>(new Set(role?.permissions ?? ["household.view", "dashboard.view"]));
  const save = useMutation({
    mutationFn: () => {
      const permissions = [...chosen];
      if (!role) return householdApi.createRole(householdId, { name, permissions });
      return householdApi.updateRole(householdId, role.id, role.is_system ? { permissions } : { name, permissions });
    },
    onSuccess: onDone,
  });

  return (
    <DialogContent size="lg">
      <form
        className="flex min-h-0 flex-1 flex-col"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate();
        }}
      >
        <DialogHeader>
          <DialogTitle>{role ? `Edit ${role.name}` : "New role"}</DialogTitle>
          <DialogDescription>
            {chosen.size} {chosen.size === 1 ? "permission" : "permissions"} switched on
          </DialogDescription>
        </DialogHeader>
        <DialogBody className="flex flex-col gap-5">
          <FormField
            id="role-name"
            label="Role name"
            hint={role?.is_system ? "Built-in roles keep their name." : undefined}
            className="max-w-sm"
          >
            <Input
              id="role-name"
              required
              disabled={role?.is_system}
              placeholder="Cook"
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </FormField>
          {catalog.data && (
            <PermissionGroups
              catalog={catalog.data}
              idPrefix="role-perm"
              isOn={(code) => chosen.has(code)}
              onToggle={(code, on) => {
                const next = new Set(chosen);
                if (on) next.add(code);
                else next.delete(code);
                setChosen(next);
              }}
            />
          )}
          <InlineError error={save.error ?? catalog.error} />
        </DialogBody>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onDone}>
            Cancel
          </Button>
          <Button type="submit" disabled={save.isPending}>
            {save.isPending ? "Saving…" : role ? "Save role" : "Create role"}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  );
}
