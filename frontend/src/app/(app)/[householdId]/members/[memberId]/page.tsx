"use client";

/**
 * One member: change their role, fine-tune single permission switches, or
 * remove them. Changes apply on their next action; no re-login needed.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { UserMinus } from "lucide-react";
import { useParams, useRouter } from "next/navigation";

import { ConfirmDialog } from "@/components/confirm-dialog";
import { InlineError } from "@/components/error-text";
import { FormField } from "@/components/form-field";
import { PageHeader } from "@/components/layout/page-header";
import { PermissionGroups } from "@/components/permission-groups";
import { CardSkeleton, ErrorState } from "@/components/states";
import { Avatar } from "@/components/ui/avatar";
import { Badge, RoleBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { NativeSelect } from "@/components/ui/select";
import { householdApi, type MemberDetail } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate, keys, useHousehold } from "@/lib/household";

export default function MemberPage() {
  const { memberId } = useParams<{ memberId: string }>();
  const { householdId, can } = useHousehold();
  const { user } = useAuth();
  const router = useRouter();
  const queryClient = useQueryClient();

  const member = useQuery({
    queryKey: keys.member(householdId, memberId),
    queryFn: () => householdApi.member(householdId, memberId),
  });
  const roles = useQuery({
    queryKey: keys.roles(householdId),
    queryFn: () => householdApi.roles(householdId),
    enabled: can("member.permissions"),
  });
  const catalog = useQuery({ queryKey: ["permission-catalog"], queryFn: householdApi.permissionCatalog });

  const afterChange = (data?: MemberDetail) => {
    if (data) queryClient.setQueryData(keys.member(householdId, memberId), data);
    queryClient.invalidateQueries({ queryKey: keys.members(householdId) });
    queryClient.invalidateQueries({ queryKey: keys.roles(householdId) });
    queryClient.invalidateQueries({ queryKey: ["household", householdId], exact: true });
  };
  const changeRole = useMutation({
    mutationFn: (roleId: string) => householdApi.changeRole(householdId, memberId, roleId),
    onSuccess: afterChange,
  });
  const setOverrides = useMutation({
    mutationFn: (overrides: Record<string, boolean>) => householdApi.setOverrides(householdId, memberId, overrides),
    onSuccess: afterChange,
  });
  const remove = useMutation({
    mutationFn: () => householdApi.removeMember(householdId, memberId),
    onSuccess: () => {
      afterChange();
      router.push(`/${householdId}/members`);
    },
  });

  const m = member.data;
  const back = { href: `/${householdId}/members`, label: "All members" };
  if (member.isPending)
    return (
      <>
        <PageHeader title="Member" back={back} />
        <div className="grid gap-(--section-gap) xl:grid-cols-[minmax(18rem,22rem)_minmax(0,1fr)]">
          <CardSkeleton />
          <CardSkeleton className="h-80" />
        </div>
      </>
    );
  if (!m)
    return (
      <>
        <PageHeader title="Member" back={back} />
        <ErrorState error={member.error} onRetry={() => member.refetch()} />
      </>
    );

  const isMe = m.user_id === user?.id;
  const isAdmin = m.role.code === "admin";
  const canManage = can("member.permissions") && m.status === "ACTIVE";
  const firstName = m.full_name.split(" ")[0];

  function toggle(code: string, value: boolean) {
    if (!m) return;
    const next = { ...m.overrides };
    const roleDefault = m.role_permissions.includes(code);
    if (value === roleDefault) delete next[code];
    else next[code] = value;
    setOverrides.mutate(next);
  }

  return (
    <>
      <PageHeader title={`${m.full_name}${isMe ? " (you)" : ""}`} back={back} />

      {/* Desktop: person on the left, permissions on the right. Phones: stacked. */}
      <div className="grid items-start gap-(--section-gap) xl:grid-cols-[minmax(18rem,22rem)_minmax(0,1fr)]">
        <div className="grid-auto-fit gap-(--section-gap) [--min:18rem] xl:sticky xl:top-[calc(var(--topbar-height)+1.5rem)] xl:flex xl:flex-col">
          <Card>
            <CardContent className="flex flex-col items-center gap-3 text-center">
              <Avatar name={m.full_name} size="xl" />
              <div className="min-w-0 max-w-full">
                <div className="truncate font-heading text-lg font-bold">{m.full_name}</div>
                <div className="truncate text-sm text-muted-foreground">{m.email}</div>
              </div>
              <div className="flex flex-wrap justify-center gap-2">
                <RoleBadge code={m.role.code} name={m.role.name} />
                {m.status === "ACTIVE" ? (
                  <Badge variant="success">Joined {formatDate(m.joined_at)}</Badge>
                ) : (
                  <Badge variant="muted">Former member</Badge>
                )}
              </div>
            </CardContent>
            {canManage && roles.data && (
              <div className="border-t p-4 sm:p-5">
                <FormField id="role" label="Role" hint="Changing the role resets their permissions to that role's.">
                  <NativeSelect
                    id="role"
                    value={m.role.id}
                    disabled={changeRole.isPending}
                    onChange={(e) => changeRole.mutate(e.target.value)}
                  >
                    {roles.data.map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.name}
                      </option>
                    ))}
                  </NativeSelect>
                </FormField>
                <div className="mt-2">
                  <InlineError error={changeRole.error} />
                </div>
              </div>
            )}
          </Card>

          {can("member.remove") && m.status === "ACTIVE" && !isMe && (
            <Card className="border-destructive/25">
              <CardHeader>
                <div>
                  <CardTitle>Remove from household</CardTitle>
                  <CardDescription>
                    They lose access straight away. Entries they made stay, marked as from a former member.
                  </CardDescription>
                </div>
              </CardHeader>
              <CardContent>
                <ConfirmDialog
                  trigger={
                    <Button variant="destructive-outline" className="w-full sm:w-auto">
                      <UserMinus aria-hidden /> Remove {firstName}
                    </Button>
                  }
                  title={`Remove ${m.full_name}?`}
                  description="They lose access to this household straight away. Entries they made stay, marked as from a former member."
                  confirmLabel={`Remove ${firstName}`}
                  pendingLabel="Removing…"
                  isPending={remove.isPending}
                  error={remove.error}
                  onConfirm={() => remove.mutate()}
                />
              </CardContent>
            </Card>
          )}
        </div>

        <Card>
          <CardHeader>
            <div>
              <CardTitle>What {isMe ? "you" : firstName} can do</CardTitle>
              <CardDescription className="max-w-prose">
                {isAdmin
                  ? "Household Admins can do everything."
                  : canManage
                    ? "Switches start from the role. Turn one on or off to make an exception for this person. It applies on their next action, with no re-login."
                    : "Based on their role and any personal exceptions."}
              </CardDescription>
            </div>
            {setOverrides.isPending && <Badge variant="info">Saving…</Badge>}
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <InlineError error={setOverrides.error} />
            {catalog.isPending && <CardSkeleton className="border-0 p-0 shadow-none" />}
            {catalog.data && (
              <PermissionGroups
                catalog={catalog.data}
                idPrefix="perm"
                isOn={(code) => m.effective_permissions.includes(code)}
                note={(code) =>
                  code in m.overrides ? <Badge variant="warning" className="ml-2 align-middle">exception</Badge> : null
                }
                disabled={!canManage || isAdmin || setOverrides.isPending}
                onToggle={toggle}
              />
            )}
          </CardContent>
        </Card>
      </div>
    </>
  );
}
