"use client";

/** Family members (wireframe: Members): members, pending invitations, invite dialog. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Mail, Send, UserPlus, Users } from "lucide-react";
import { useState } from "react";

import { ConfirmDialog } from "@/components/confirm-dialog";
import { DataTable } from "@/components/data-table";
import { InlineError } from "@/components/error-text";
import { FormField } from "@/components/form-field";
import { PageHeader, Section } from "@/components/layout/page-header";
import { EmptyState, ErrorState, ListSkeleton } from "@/components/states";
import { Avatar } from "@/components/ui/avatar";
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
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/select";
import { householdApi, type Invitation, type Member } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate, keys, useHousehold } from "@/lib/household";

export default function MembersPage() {
  const { user } = useAuth();
  const { householdId, can } = useHousehold();
  const queryClient = useQueryClient();
  const [inviteOpen, setInviteOpen] = useState(false);

  const members = useQuery({ queryKey: keys.members(householdId), queryFn: () => householdApi.members(householdId) });
  const invitations = useQuery({
    queryKey: keys.invitations(householdId),
    queryFn: () => householdApi.invitations(householdId),
    enabled: can("member.invite"),
  });
  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: keys.invitations(householdId) });
    queryClient.invalidateQueries({ queryKey: keys.members(householdId) });
  };

  const pending = invitations.data?.results.filter((i) => i.status !== "REVOKED") ?? [];
  const usage = invitations.data;
  const you = (m: Member) => (m.user_id === user?.id ? " (you)" : "");

  return (
    <>
      <PageHeader
        title="Family members"
        description="People who can log in to this household. Tap someone to change their role or permissions."
        meta={
          usage && (
            <span className="flex items-center gap-2">
              <span className="h-1.5 w-24 overflow-hidden rounded-full bg-muted" aria-hidden>
                <span
                  className="block h-full rounded-full bg-primary"
                  style={{ width: `${Math.min(100, (usage.places_used / usage.member_limit) * 100)}%` }}
                />
              </span>
              Free plan · {usage.places_used} of {usage.member_limit} places used
            </span>
          )
        }
        actions={
          can("member.invite") && (
            <Dialog open={inviteOpen} onOpenChange={setInviteOpen}>
              <DialogTrigger asChild>
                <Button>
                  <UserPlus aria-hidden /> Invite member
                </Button>
              </DialogTrigger>
              <InviteDialog
                householdId={householdId}
                onDone={() => {
                  setInviteOpen(false);
                  refresh();
                }}
              />
            </Dialog>
          )
        }
      />

      <Card className="overflow-hidden">
        {members.isPending ? (
          <ListSkeleton />
        ) : members.isError ? (
          <div className="p-4 sm:p-5">
            <ErrorState error={members.error} onRetry={() => members.refetch()} />
          </div>
        ) : members.data.results.length === 0 ? (
          <EmptyState icon={Users} title="No members yet" />
        ) : (
          <DataTable
            caption="Household members"
            rows={members.data.results}
            rowKey={(m) => m.id}
            rowHref={(m) => `/${householdId}/members/${m.id}`}
            columns={[
              {
                key: "name",
                header: "Name",
                cell: (m) => (
                  <span className="flex min-w-0 items-center gap-3">
                    <Avatar name={m.full_name} />
                    <span className="min-w-0">
                      <span className="block truncate font-semibold">
                        {m.full_name}
                        {you(m)}
                      </span>
                      <span className="block truncate text-xs text-muted-foreground">{m.email}</span>
                    </span>
                  </span>
                ),
              },
              { key: "role", header: "Role", cell: (m) => <RoleBadge code={m.role.code} name={m.role.name} /> },
              {
                key: "joined",
                header: "Joined",
                hideBelow: "md",
                cell: (m) => <span className="whitespace-nowrap text-muted-foreground">{formatDate(m.joined_at)}</span>,
              },
            ]}
            mobileRow={(m) => (
              <div className="flex items-center gap-3">
                <Avatar name={m.full_name} />
                <div className="min-w-0 flex-1">
                  <div className="truncate text-sm font-semibold">
                    {m.full_name}
                    {you(m)}
                  </div>
                  <div className="truncate text-xs text-muted-foreground">{m.email}</div>
                  <div className="mt-1.5 flex flex-wrap items-center gap-2">
                    <RoleBadge code={m.role.code} name={m.role.name} />
                    <span className="text-xs text-subtle-foreground">Joined {formatDate(m.joined_at)}</span>
                  </div>
                </div>
              </div>
            )}
          />
        )}
      </Card>

      {can("member.invite") && (
        <Section
          title="Invitations"
          description="Invitations that have not been accepted yet. A link works for 7 days."
        >
          <Card className="overflow-hidden">
            {invitations.isPending ? (
              <ListSkeleton rows={2} />
            ) : invitations.isError ? (
              <div className="p-4 sm:p-5">
                <ErrorState error={invitations.error} onRetry={() => invitations.refetch()} />
              </div>
            ) : pending.length === 0 ? (
              <EmptyState
                icon={Mail}
                title="No invitations waiting"
                description="Invite your spouse, parents or grown-up children so they can add their own entries."
              />
            ) : (
              <DataTable
                caption="Pending invitations"
                rows={pending}
                rowKey={(i) => i.id}
                columns={[
                  {
                    key: "email",
                    header: "Email",
                    cell: (i) => (
                      <span className="flex min-w-0 items-center gap-3">
                        <InviteIcon />
                        <span className="truncate font-semibold">{i.email}</span>
                      </span>
                    ),
                  },
                  { key: "role", header: "Role", cell: (i) => <RoleBadge code={i.role.code} name={i.role.name} /> },
                  {
                    key: "sent",
                    header: "Sent",
                    hideBelow: "lg",
                    cell: (i) => <span className="whitespace-nowrap text-muted-foreground">{formatDate(i.created_at)}</span>,
                  },
                  { key: "status", header: "Status", hideBelow: "md", cell: (i) => <InviteStatus invitation={i} /> },
                  {
                    key: "actions",
                    header: <span className="sr-only">Actions</span>,
                    align: "right",
                    cell: (i) => <InvitationActions householdId={householdId} invitation={i} onChange={refresh} />,
                  },
                ]}
                mobileRow={(i) => (
                  <div className="flex flex-col gap-3">
                    <div className="flex items-start gap-3">
                      <InviteIcon />
                      <div className="min-w-0 flex-1">
                        <div className="truncate text-sm font-semibold">{i.email}</div>
                        <div className="mt-1.5 flex flex-wrap items-center gap-2">
                          <RoleBadge code={i.role.code} name={i.role.name} />
                          <InviteStatus invitation={i} />
                        </div>
                      </div>
                    </div>
                    <InvitationActions householdId={householdId} invitation={i} onChange={refresh} stretch />
                  </div>
                )}
              />
            )}
          </Card>
        </Section>
      )}
    </>
  );
}

function InviteIcon() {
  return (
    <span className="flex size-10 shrink-0 items-center justify-center rounded-full border border-dashed border-gray-400 text-muted-foreground">
      <Mail className="size-4" aria-hidden />
    </span>
  );
}

function InviteStatus({ invitation }: { invitation: Invitation }) {
  return invitation.status === "EXPIRED" ? (
    <Badge variant="warning">Expired</Badge>
  ) : (
    <span className="text-xs whitespace-nowrap text-muted-foreground">Expires {formatDate(invitation.expires_at)}</span>
  );
}

function InvitationActions({
  householdId,
  invitation,
  onChange,
  stretch,
}: {
  householdId: string;
  invitation: Invitation;
  onChange: () => void;
  stretch?: boolean;
}) {
  const resend = useMutation({
    mutationFn: () => householdApi.resendInvitation(householdId, invitation.id),
    onSuccess: onChange,
  });
  const revoke = useMutation({
    mutationFn: () => householdApi.revokeInvitation(householdId, invitation.id),
    onSuccess: onChange,
  });
  const expired = invitation.status === "EXPIRED";
  return (
    <div className="flex flex-col items-end gap-1.5">
      <div className={stretch ? "grid w-full grid-cols-2 gap-2" : "flex gap-2"}>
        <Button size="sm" variant="outline" disabled={resend.isPending} onClick={() => resend.mutate()}>
          <Send aria-hidden /> {resend.isSuccess ? "Sent" : "Resend"}
        </Button>
        {!expired && (
          <ConfirmDialog
            trigger={
              <Button size="sm" variant="ghost" className="text-destructive hover:bg-destructive-soft hover:text-destructive">
                Cancel invite
              </Button>
            }
            title="Cancel this invitation?"
            description={
              <>
                The link sent to <strong className="text-foreground">{invitation.email}</strong> will stop working. You
                can invite them again later.
              </>
            }
            confirmLabel="Cancel invitation"
            pendingLabel="Cancelling…"
            isPending={revoke.isPending}
            error={revoke.error}
            onConfirm={() => revoke.mutate()}
          />
        )}
      </div>
      <InlineError error={resend.error} />
    </div>
  );
}

function InviteDialog({ householdId, onDone }: { householdId: string; onDone: () => void }) {
  const roles = useQuery({ queryKey: keys.roles(householdId), queryFn: () => householdApi.roles(householdId) });
  const [email, setEmail] = useState("");
  const [roleId, setRoleId] = useState("");
  const defaultRole = roles.data?.find((r) => r.code === "member")?.id || "";
  const invite = useMutation({
    mutationFn: () => householdApi.invite(householdId, { email, role_id: roleId || defaultRole }),
    onSuccess: () => {
      setEmail("");
      setRoleId("");
      onDone();
    },
  });

  return (
    <DialogContent>
      <form
        className="flex min-h-0 flex-1 flex-col"
        onSubmit={(e) => {
          e.preventDefault();
          invite.mutate();
        }}
      >
        <DialogHeader>
          <DialogTitle>Invite someone by email</DialogTitle>
          <DialogDescription>
            They get an email with a link that works for 7 days. If they don&apos;t have an account yet, they sign up
            with this email.
          </DialogDescription>
        </DialogHeader>
        <DialogBody className="grid-auto-fit gap-4 [--min:14rem]">
          <FormField id="invite-email" label="Email">
            <Input
              id="invite-email"
              type="email"
              required
              autoComplete="off"
              placeholder="sunita@example.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </FormField>
          <FormField id="invite-role" label="Role" hint="You can change this later.">
            <NativeSelect id="invite-role" value={roleId || defaultRole} onChange={(e) => setRoleId(e.target.value)}>
              {roles.data?.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name}
                </option>
              ))}
            </NativeSelect>
          </FormField>
          <div className="col-span-full">
            <InlineError error={invite.error} />
          </div>
        </DialogBody>
        <DialogFooter>
          <Button type="submit" disabled={invite.isPending}>
            <Send aria-hidden /> {invite.isPending ? "Sending…" : "Send invitation"}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  );
}
