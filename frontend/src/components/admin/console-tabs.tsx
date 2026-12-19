"use client";

/** The five sections of the Super Admin console. Metadata only: no amounts anywhere. */
import { keepPreviousData, useMutation, useQuery, useQueryClient, type QueryKey } from "@tanstack/react-query";
import {
  Activity,
  Ban,
  Building2,
  ChevronLeft,
  ChevronRight,
  CircleCheck,
  Eye,
  LifeBuoy,
  MoreHorizontal,
  Pencil,
  RotateCcw,
  Search,
  Users,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { activityLabel } from "@/components/activity-labels";
import { DataTable } from "@/components/data-table";
import { InlineError } from "@/components/error-text";
import { FormField, FormGrid } from "@/components/form-field";
import { Section } from "@/components/layout/page-header";
import { EmptyState, ErrorState, ListSkeleton } from "@/components/states";
import { Badge } from "@/components/ui/badge";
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
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import {
  adminApi,
  ApiError,
  type AdminHousehold,
  type AdminUpgradeRequest,
  type AdminUser,
  type Plan,
  type PlanFeatureRow,
  type SupportGrant,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate, formatDateTime } from "@/lib/household";
import { cn } from "@/lib/utils";

/** A console query. If the 60-minute admin session ran out, send the person back to the code screen. */
export function useAdminQuery<T>(queryKey: QueryKey, queryFn: () => Promise<T>) {
  const queryClient = useQueryClient();
  // keepPreviousData: while a new search loads, the old rows stay (no flash, open menus stay open).
  const q = useQuery({ queryKey: ["admin", ...queryKey], queryFn, retry: false, staleTime: 0, placeholderData: keepPreviousData });
  useEffect(() => {
    if (q.error instanceof ApiError && q.error.code === "admin_2fa_required") {
      queryClient.resetQueries({ queryKey: ["admin", "metrics"] });
    }
  }, [q.error, queryClient]);
  return q;
}

export const count = (n: number) => new Intl.NumberFormat("en-IN").format(n);

function StatusBadge({ status }: { status: string }) {
  if (status === "ACTIVE") return <Badge variant="success">Active</Badge>;
  if (status === "SUSPENDED") return <Badge variant="danger">Suspended</Badge>;
  return <Badge variant="muted">{status.replaceAll("_", " ").toLowerCase()}</Badge>;
}

// ---- Households -----------------------------------------------------------------

type HouseholdDialog = { kind: "status" | "plan" | "support"; row: AdminHousehold } | null;

const HOUSEHOLD_SORTS = {
  newest: { label: "Newest first", compare: (a: AdminHousehold, b: AdminHousehold) => b.created_at.localeCompare(a.created_at) },
  active: {
    label: "Recently active",
    compare: (a: AdminHousehold, b: AdminHousehold) => (b.last_activity ?? "").localeCompare(a.last_activity ?? ""),
  },
  entries: { label: "Most entries", compare: (a: AdminHousehold, b: AdminHousehold) => b.transactions - a.transactions },
  members: { label: "Most members", compare: (a: AdminHousehold, b: AdminHousehold) => b.members - a.members },
  name: { label: "Name A–Z", compare: (a: AdminHousehold, b: AdminHousehold) => a.name.localeCompare(b.name) },
};
type HouseholdSort = keyof typeof HOUSEHOLD_SORTS;

/** Search box and selects in one row on wide screens, stacked on phones. */
function Toolbar({ children }: { children: React.ReactNode }) {
  return <div className="flex flex-col gap-2 sm:flex-row sm:items-center [&>*:first-child]:flex-1">{children}</div>;
}

const PAGE_SIZE = 25;

/** Client-side paging for long console lists: "Showing 1–25 of 44". */
function usePage<T>(rows: T[], resetKey: string) {
  const [page, setPage] = useState(1);
  const [key, setKey] = useState(resetKey);
  if (key !== resetKey) {
    setKey(resetKey);
    setPage(1);
  }
  const pages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
  const current = Math.min(page, pages);
  const start = (current - 1) * PAGE_SIZE;
  return { rows: rows.slice(start, start + PAGE_SIZE), page: current, pages, start, total: rows.length, setPage };
}

function Pager({ p }: { p: ReturnType<typeof usePage<unknown>> }) {
  if (p.total === 0) return null;
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 text-sm text-muted-foreground">
      <span>
        Showing {p.start + 1}–{Math.min(p.start + PAGE_SIZE, p.total)} of {count(p.total)}
      </span>
      {p.pages > 1 && (
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" disabled={p.page === 1} onClick={() => p.setPage(p.page - 1)}>
            <ChevronLeft aria-hidden /> Previous
          </Button>
          <span>
            Page {p.page} of {p.pages}
          </span>
          <Button variant="outline" size="sm" disabled={p.page === p.pages} onClick={() => p.setPage(p.page + 1)}>
            Next <ChevronRight aria-hidden />
          </Button>
        </div>
      )}
    </div>
  );
}

/** One-tap filters with counts, e.g. All 12 · Active 10 · Suspended 2. */
function FilterChips({
  label,
  value,
  onChange,
  options,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  options: { value: string; label: string; n: number }[];
}) {
  return (
    <div role="group" aria-label={label} className="no-scrollbar -mx-(--gutter) flex gap-1.5 overflow-x-auto px-(--gutter)">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          aria-pressed={value === o.value}
          onClick={() => onChange(o.value)}
          className={cn(
            "flex min-h-9 shrink-0 items-center gap-1.5 rounded-full border px-3 text-sm font-medium transition-colors focus-visible:ring-[3px] focus-visible:ring-ring/40 focus-visible:outline-none",
            value === o.value ? "border-foreground bg-foreground text-background" : "bg-card text-muted-foreground hover:text-foreground",
          )}
        >
          {o.label}
          <span className={cn("rounded-full px-1.5 text-xs tabular-nums", value === o.value ? "bg-background/20" : "bg-muted")}>{o.n}</span>
        </button>
      ))}
    </div>
  );
}

export function HouseholdsTab() {
  const [q, setQ] = useState("");
  const list = useAdminQuery(["households", q], () => adminApi.households(q));
  const [dialog, setDialog] = useState<HouseholdDialog>(null);
  const [status, setStatus] = useState("ALL");
  const [plan, setPlan] = useState("ALL");
  const [sort, setSort] = useState<HouseholdSort>("newest");
  const all = list.data ?? [];
  const plans = [...new Set(all.map((r) => r.plan_name ?? "No plan"))].sort();
  const rows = all
    .filter((r) => status === "ALL" || r.status === status)
    .filter((r) => plan === "ALL" || (r.plan_name ?? "No plan") === plan)
    .sort(HOUSEHOLD_SORTS[sort].compare);
  const paged = usePage(rows, `${q}|${status}|${plan}|${sort}`);

  const actions = (row: AdminHousehold) => (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon-sm" aria-label={`Actions for ${row.name}`}>
          <MoreHorizontal aria-hidden />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        <DropdownMenuItem onSelect={() => setDialog({ kind: "support", row })}>
          <LifeBuoy aria-hidden /> Support access
        </DropdownMenuItem>
        <DropdownMenuItem onSelect={() => setDialog({ kind: "plan", row })}>
          <Pencil aria-hidden /> Change plan
        </DropdownMenuItem>
        {row.status !== "DELETION_PENDING" && (
          <DropdownMenuItem
            onSelect={() => setDialog({ kind: "status", row })}
            className={row.status === "ACTIVE" ? "text-destructive [&_svg]:text-destructive" : undefined}
          >
            {row.status === "ACTIVE" ? <Ban aria-hidden /> : <RotateCcw aria-hidden />} {row.status === "ACTIVE" ? "Suspend" : "Reactivate"}
          </DropdownMenuItem>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  );

  return (
    <Section
      title="Households"
      description="Name, plan, number of members and entries. To look inside, ask for support access: the household Admin must approve."
    >
      <Toolbar>
        <SearchBox value={q} onChange={setQ} label="Search households by name" />
        <NativeSelect aria-label="Plan" value={plan} onChange={(e) => setPlan(e.target.value)} className="sm:w-40">
          <option value="ALL">All plans</option>
          {plans.map((p) => (
            <option key={p} value={p}>{p}</option>
          ))}
        </NativeSelect>
        <NativeSelect aria-label="Sort by" value={sort} onChange={(e) => setSort(e.target.value as HouseholdSort)} className="sm:w-44">
          {Object.entries(HOUSEHOLD_SORTS).map(([k, v]) => (
            <option key={k} value={k}>{v.label}</option>
          ))}
        </NativeSelect>
      </Toolbar>
      <FilterChips
        label="Household status"
        value={status}
        onChange={setStatus}
        options={[
          { value: "ALL", label: "All", n: all.length },
          { value: "ACTIVE", label: "Active", n: all.filter((r) => r.status === "ACTIVE").length },
          { value: "SUSPENDED", label: "Suspended", n: all.filter((r) => r.status === "SUSPENDED").length },
          { value: "DELETION_PENDING", label: "Being deleted", n: all.filter((r) => r.status === "DELETION_PENDING").length },
        ]}
      />
      <Card className="overflow-hidden p-0">
        {list.isPending ? (
          <ListSkeleton />
        ) : list.isError ? (
          <ErrorState error={list.error} onRetry={() => list.refetch()} />
        ) : rows.length === 0 ? (
          <EmptyState icon={Building2} title="No households found" description="Try another search or filter." />
        ) : (
          <DataTable
            caption="Households"
            rows={paged.rows}
            rowKey={(r) => r.id}
            columns={[
              { key: "name", header: "Household", cell: (r) => <span className="font-semibold">{r.name}</span> },
              { key: "status", header: "Status", cell: (r) => <StatusBadge status={r.status} /> },
              { key: "plan", header: "Plan", cell: (r) => r.plan_name ?? "–" },
              { key: "members", header: "Members", align: "right", cell: (r) => count(r.members) },
              { key: "txns", header: "Entries", align: "right", hideBelow: "md", cell: (r) => count(r.transactions) },
              {
                key: "last",
                header: "Last entry",
                hideBelow: "lg",
                cell: (r) => (r.last_activity ? formatDate(r.last_activity) : "–"),
              },
              { key: "created", header: "Created", hideBelow: "lg", cell: (r) => formatDate(r.created_at) },
              { key: "actions", header: <span className="sr-only">Actions</span>, align: "right", cell: actions },
            ]}
            mobileRow={(r) => (
              <div className="flex items-start gap-3">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="truncate font-semibold">{r.name}</span>
                    <StatusBadge status={r.status} />
                  </div>
                  <div className="mt-0.5 text-xs text-muted-foreground">
                    {r.plan_name ?? "No plan"} · {r.members} member{r.members === 1 ? "" : "s"} · {count(r.transactions)} entries
                  </div>
                </div>
                {actions(r)}
              </div>
            )}
          />
        )}
      </Card>
      <Pager p={paged} />
      {dialog?.kind === "status" && (
        <ReasonDialog
          title={dialog.row.status === "ACTIVE" ? `Suspend ${dialog.row.name}?` : `Reactivate ${dialog.row.name}?`}
          description={
            dialog.row.status === "ACTIVE"
              ? "Members can still log in and look, but nobody can add or change anything until you reactivate it. Their data is kept."
              : "Members can add and change things again."
          }
          confirmLabel={dialog.row.status === "ACTIVE" ? "Suspend household" : "Reactivate household"}
          destructive={dialog.row.status === "ACTIVE"}
          invalidate={["admin"]}
          run={(reason) =>
            adminApi.householdStatus(dialog.row.id, dialog.row.status === "ACTIVE" ? "suspend" : "reactivate", reason)
          }
          onClose={() => setDialog(null)}
        />
      )}
      {dialog?.kind === "plan" && <ChangePlanDialog row={dialog.row} onClose={() => setDialog(null)} />}
      {dialog?.kind === "support" && <SupportDialog row={dialog.row} onClose={() => setDialog(null)} />}
    </Section>
  );
}

function SearchBox({ value, onChange, label }: { value: string; onChange: (v: string) => void; label: string }) {
  const [text, setText] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => onChange(text.trim()), 300);
    return () => clearTimeout(t);
  }, [text, onChange]);
  return (
    <div className="relative w-full sm:max-w-sm">
      <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
      <Input type="search" aria-label={label} placeholder="Search…" value={text} onChange={(e) => setText(e.target.value)} className="pl-9" />
    </div>
  );
}

/** Every Super Admin action needs a written reason; it goes into the audit log. */
function ReasonDialog({
  title,
  description,
  confirmLabel,
  destructive,
  run,
  invalidate,
  onClose,
}: {
  title: string;
  description: string;
  confirmLabel: string;
  destructive?: boolean;
  run: (reason: string) => Promise<unknown>;
  invalidate: QueryKey;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const [reason, setReason] = useState("");
  const m = useMutation({
    mutationFn: () => run(reason.trim()),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: invalidate });
      onClose();
    },
  });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent size="sm">
        <form
          className="contents"
          onSubmit={(e) => {
            e.preventDefault();
            m.mutate();
          }}
        >
          <DialogHeader>
            <DialogTitle>{title}</DialogTitle>
            <DialogDescription>{description}</DialogDescription>
          </DialogHeader>
          <DialogBody className="flex flex-col gap-3">
            <FormField id="reason" label="Reason" hint="Saved in the audit log.">
              <Input id="reason" value={reason} onChange={(e) => setReason(e.target.value)} maxLength={300} autoFocus />
            </FormField>
            <InlineError error={m.error} />
          </DialogBody>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" variant={destructive ? "destructive" : "default"} disabled={!reason.trim() || m.isPending}>
              {m.isPending ? "Working…" : confirmLabel}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function ChangePlanDialog({ row, onClose }: { row: AdminHousehold; onClose: () => void }) {
  const queryClient = useQueryClient();
  const plans = useAdminQuery(["plans"], adminApi.plans);
  const [code, setCode] = useState(row.plan_code ?? "free");
  const [end, setEnd] = useState("");
  const [note, setNote] = useState("");
  const chosen = plans.data?.find((p) => p.code === code);
  const m = useMutation({
    mutationFn: () => adminApi.changePlan(row.id, { plan_code: code, current_period_end: end || null, note }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin"] });
      onClose();
    },
  });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent size="sm">
        <DialogHeader>
          <DialogTitle>Change plan for {row.name}</DialogTitle>
          <DialogDescription>
            Moving to a smaller plan never deletes data. The household just can&apos;t add more of anything over the new limits.
          </DialogDescription>
        </DialogHeader>
        <DialogBody>
          <FormGrid>
            <FormField id="plan" label="Plan" className="col-span-full">
              <NativeSelect id="plan" value={code} onChange={(e) => setCode(e.target.value)}>
                {plans.data?.map((p) => (
                  <option key={p.id} value={p.code}>
                    {p.name}
                    {p.is_public ? "" : " (not offered publicly)"}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            {chosen && !chosen.is_default && (
              <FormField id="end" label="Paid until" hint="After this date the household moves back to Free (7 days' grace if payment is due).">
                <Input id="end" type="date" value={end} onChange={(e) => setEnd(e.target.value)} />
              </FormField>
            )}
            <FormField id="note" label="Note" optional className="col-span-full">
              <Input id="note" value={note} onChange={(e) => setNote(e.target.value)} maxLength={300} />
            </FormField>
          </FormGrid>
          <div className="mt-3">
            <InlineError error={m.error} />
          </div>
        </DialogBody>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={() => m.mutate()} disabled={m.isPending || (chosen && !chosen.is_default && !end)}>
            {m.isPending ? "Saving…" : "Change plan"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

const GRANT_TEXT: Record<SupportGrant["status"], string> = {
  REQUESTED: "Waiting for the Admin",
  ACTIVE: "Approved",
  REJECTED: "Declined",
  REVOKED: "Ended by the Admin",
  EXPIRED: "Ended",
};

function SupportDialog({ row, onClose }: { row: AdminHousehold; onClose: () => void }) {
  const queryClient = useQueryClient();
  const grants = useAdminQuery(["grants", row.id], () => adminApi.grants(row.id));
  const [reason, setReason] = useState("");
  const ask = useMutation({
    mutationFn: () => adminApi.requestAccess(row.id, reason.trim()),
    onSuccess: () => {
      setReason("");
      queryClient.invalidateQueries({ queryKey: ["admin", "grants", row.id] });
    },
  });
  const active = grants.data?.find((g) => g.status === "ACTIVE");
  const waiting = grants.data?.some((g) => g.status === "REQUESTED");

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent size="md">
        <DialogHeader>
          <DialogTitle>Support access: {row.name}</DialogTitle>
          <DialogDescription>
            You can only look inside when the household Admin approves. Access is read-only, lasts up to 72 hours, and every page you open is listed in their Activity.
          </DialogDescription>
        </DialogHeader>
        <DialogBody className="flex flex-col gap-4">
          {active && (
            <div className="flex flex-col gap-3 rounded-md border border-success/25 bg-success-soft p-4 text-sm sm:flex-row sm:items-center">
              <span className="flex-1 text-success">
                Approved by {active.decided_by} until {active.expires_at && formatDateTime(active.expires_at)}.
              </span>
              <Button asChild size="sm">
                <Link href={`/${row.id}`}>
                  <Eye aria-hidden /> Open read-only
                </Link>
              </Button>
            </div>
          )}
          {grants.isPending ? (
            <ListSkeleton rows={2} />
          ) : grants.isError ? (
            <ErrorState error={grants.error} onRetry={() => grants.refetch()} />
          ) : grants.data.length > 0 ? (
            <ul className="divide-y rounded-md border text-sm" aria-label="Earlier requests">
              {grants.data.map((g) => (
                <li key={g.id} className="flex flex-col gap-0.5 px-3 py-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-medium">{GRANT_TEXT[g.status]}</span>
                    <span className="text-xs text-muted-foreground">{formatDateTime(g.created_at)}</span>
                  </div>
                  <span className="break-words text-muted-foreground">{g.reason}</span>
                  {g.views > 0 && <span className="text-xs text-muted-foreground">{g.views} pages viewed</span>}
                </li>
              ))}
            </ul>
          ) : null}
          {!active && !waiting && (
            <form
              className="flex flex-col gap-3"
              onSubmit={(e) => {
                e.preventDefault();
                ask.mutate();
              }}
            >
              <FormField id="support-reason" label="Why do you need to look?" hint="The household Admins see this, by email and in the app.">
                <Input
                  id="support-reason"
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  maxLength={300}
                  placeholder="e.g. Ticket 1042: budget totals look wrong"
                />
              </FormField>
              <InlineError error={ask.error} />
              <Button type="submit" className="sm:self-end" disabled={reason.trim().length < 10 || ask.isPending}>
                <LifeBuoy aria-hidden /> {ask.isPending ? "Sending…" : "Ask the Admin"}
              </Button>
            </form>
          )}
        </DialogBody>
      </DialogContent>
    </Dialog>
  );
}

// ---- Users -----------------------------------------------------------------------

export function UsersTab() {
  const { user: me } = useAuth();
  const [q, setQ] = useState("");
  const list = useAdminQuery(["users", q], () => adminApi.users(q));
  const [target, setTarget] = useState<AdminUser | null>(null);
  const [filter, setFilter] = useState("ALL");
  const all = list.data ?? [];
  const tests: Record<string, (u: AdminUser) => boolean> = {
    ALL: () => true,
    ACTIVE: (u) => u.status === "ACTIVE",
    SUSPENDED: (u) => u.status === "SUSPENDED",
    UNVERIFIED: (u) => !u.is_email_verified,
    STAFF: (u) => u.is_platform_admin,
  };
  const rows = all.filter(tests[filter]);
  const paged = usePage(rows, `${q}|${filter}`);

  const action = (u: AdminUser) =>
    u.id === me?.id || u.status === "DELETED" ? null : (
      <Button
        variant={u.status === "ACTIVE" ? "destructive-outline" : "outline"}
        size="sm"
        onClick={() => setTarget(u)}
      >
        {u.status === "ACTIVE" ? "Suspend" : "Reactivate"}
      </Button>
    );

  return (
    <Section title="Users" description="Everyone with an account. Suspending logs a person out everywhere and stops them logging in.">
      <SearchBox value={q} onChange={setQ} label="Search users by name or email" />
      <FilterChips
        label="User filter"
        value={filter}
        onChange={setFilter}
        options={[
          { value: "ALL", label: "All", n: all.length },
          { value: "ACTIVE", label: "Active", n: all.filter(tests.ACTIVE).length },
          { value: "SUSPENDED", label: "Suspended", n: all.filter(tests.SUSPENDED).length },
          { value: "UNVERIFIED", label: "Email not verified", n: all.filter(tests.UNVERIFIED).length },
          { value: "STAFF", label: "Staff", n: all.filter(tests.STAFF).length },
        ]}
      />
      <Card className="overflow-hidden p-0">
        {list.isPending ? (
          <ListSkeleton />
        ) : list.isError ? (
          <ErrorState error={list.error} onRetry={() => list.refetch()} />
        ) : rows.length === 0 ? (
          <EmptyState icon={Users} title="No users found" description="Try another search or filter." />
        ) : (
          <DataTable
            caption="Users"
            rows={paged.rows}
            rowKey={(u) => u.id}
            columns={[
              {
                key: "name",
                header: "Person",
                cell: (u) => (
                  <div className="min-w-0">
                    <div className="flex items-center gap-2 font-semibold">
                      {u.full_name}
                      {u.is_platform_admin && <Badge variant="admin">Staff</Badge>}
                    </div>
                    <div className="text-xs break-all text-muted-foreground">{u.email}</div>
                  </div>
                ),
              },
              { key: "status", header: "Status", cell: (u) => <StatusBadge status={u.status} /> },
              {
                key: "verified",
                header: "Email",
                hideBelow: "md",
                cell: (u) => (u.is_email_verified ? "Verified" : <span className="text-warning">Not verified</span>),
              },
              { key: "hh", header: "Households", align: "right", cell: (u) => `${u.households}${u.admin_of ? ` (Admin of ${u.admin_of})` : ""}` },
              { key: "joined", header: "Joined", hideBelow: "lg", cell: (u) => formatDate(u.date_joined) },
              { key: "login", header: "Last login", hideBelow: "lg", cell: (u) => (u.last_login ? formatDateTime(u.last_login) : "–") },
              { key: "action", header: <span className="sr-only">Actions</span>, align: "right", cell: action },
            ]}
            mobileRow={(u) => (
              <div className="flex flex-col gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-semibold">{u.full_name}</span>
                  <StatusBadge status={u.status} />
                  {u.is_platform_admin && <Badge variant="admin">Staff</Badge>}
                </div>
                <div className="text-xs break-all text-muted-foreground">
                  {u.email} · {u.households} household{u.households === 1 ? "" : "s"}
                </div>
                {action(u) && <div>{action(u)}</div>}
              </div>
            )}
          />
        )}
      </Card>
      <Pager p={paged} />
      {target && (
        <ReasonDialog
          title={target.status === "ACTIVE" ? `Suspend ${target.full_name}?` : `Reactivate ${target.full_name}?`}
          description={
            target.status === "ACTIVE"
              ? "They are logged out on every device and cannot log in. Their households and data are kept."
              : "They can log in again."
          }
          confirmLabel={target.status === "ACTIVE" ? "Suspend user" : "Reactivate user"}
          destructive={target.status === "ACTIVE"}
          invalidate={["admin", "users"]}
          run={(reason) => adminApi.userStatus(target.id, target.status === "ACTIVE" ? "suspend" : "reactivate", reason)}
          onClose={() => setTarget(null)}
        />
      )}
    </Section>
  );
}

// ---- Plans -----------------------------------------------------------------------

export function PlansTab() {
  const plans = useAdminQuery(["plans"], adminApi.plans);
  const [editing, setEditing] = useState<Plan | null>(null);
  return (
    <Section
      title="Plans"
      description="What each plan allows. Changes apply straight away to every household on that plan. Lowering a limit never deletes data."
    >
      {plans.isPending ? (
        <ListSkeleton />
      ) : plans.isError ? (
        <ErrorState error={plans.error} onRetry={() => plans.refetch()} />
      ) : (
        <div className="grid-auto-fit gap-4 [--min:20rem]">
          {plans.data.map((p) => (
            <Card key={p.id} className="flex flex-col gap-3 p-5">
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="font-heading text-lg font-semibold">{p.name}</h3>
                {p.is_default && <Badge variant="info">Default</Badge>}
                <Badge variant={p.is_public ? "success" : "muted"}>{p.is_public ? "Offered" : "Hidden"}</Badge>
              </div>
              <div className="text-sm text-muted-foreground">
                {p.price_monthly && Number(p.price_monthly) > 0
                  ? `₹${Number(p.price_monthly)} a month · ₹${Number(p.price_yearly ?? 0)} a year`
                  : "Free"}
              </div>
              {p.description && <p className="text-sm">{p.description}</p>}
              <ul className="divide-y text-sm">
                {p.features.map((f) => (
                  <li key={f.code} className="flex justify-between gap-3 py-1.5">
                    <span className="text-muted-foreground">{f.label}</span>
                    <span className="font-medium tabular-nums">{featureValue(f)}</span>
                  </li>
                ))}
              </ul>
              <Button variant="outline" className="mt-auto" onClick={() => setEditing(p)}>
                <Pencil aria-hidden /> Edit {p.name}
              </Button>
            </Card>
          ))}
        </div>
      )}
      {editing && <PlanDialog plan={editing} onClose={() => setEditing(null)} />}
    </Section>
  );
}

function featureValue(f: PlanFeatureRow) {
  if (f.kind === "switch") return f.enabled ? "Yes" : "No";
  if (!f.enabled) return "Off";
  return f.limit === null ? "No limit" : `${f.limit}${f.unit === "MB" ? " MB" : ""}`;
}

function PlanDialog({ plan, onClose }: { plan: Plan; onClose: () => void }) {
  const queryClient = useQueryClient();
  const [name, setName] = useState(plan.name);
  const [description, setDescription] = useState(plan.description);
  const [monthly, setMonthly] = useState(plan.price_monthly ?? "");
  const [yearly, setYearly] = useState(plan.price_yearly ?? "");
  const [isPublic, setIsPublic] = useState(plan.is_public);
  const [features, setFeatures] = useState(
    plan.features.map((f) => ({ ...f, limitText: f.limit === null ? "" : String(f.limit) })),
  );
  const m = useMutation({
    mutationFn: () =>
      adminApi.updatePlan(plan.id, {
        name,
        description,
        price_monthly: monthly === "" ? null : String(monthly),
        price_yearly: yearly === "" ? null : String(yearly),
        is_public: isPublic,
        features: features.map((f) => ({
          code: f.code,
          enabled: f.enabled,
          limit: f.kind === "limit" && f.limitText !== "" ? Number(f.limitText) : null,
        })),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin", "plans"] });
      onClose();
    },
  });
  const patch = (code: string, change: Partial<(typeof features)[number]>) =>
    setFeatures((rows) => rows.map((r) => (r.code === code ? { ...r, ...change } : r)));

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent size="lg">
        <DialogHeader>
          <DialogTitle>Edit {plan.name} plan</DialogTitle>
          <DialogDescription>Plan code: {plan.code} (cannot change). Leave a limit empty for no limit.</DialogDescription>
        </DialogHeader>
        <DialogBody className="flex flex-col gap-5">
          <FormGrid>
            <FormField id="plan-name" label="Name">
              <Input id="plan-name" value={name} onChange={(e) => setName(e.target.value)} maxLength={60} />
            </FormField>
            <FormField id="plan-monthly" label="Price a month (₹)" optional>
              <Input id="plan-monthly" inputMode="decimal" value={monthly} onChange={(e) => setMonthly(e.target.value)} />
            </FormField>
            <FormField id="plan-yearly" label="Price a year (₹)" optional>
              <Input id="plan-yearly" inputMode="decimal" value={yearly} onChange={(e) => setYearly(e.target.value)} />
            </FormField>
            <FormField id="plan-desc" label="Description" optional className="col-span-full">
              <Input id="plan-desc" value={description} onChange={(e) => setDescription(e.target.value)} maxLength={300} />
            </FormField>
          </FormGrid>
          <label className="flex min-h-11 items-center justify-between gap-3 rounded-md border px-3 text-sm font-medium">
            Offer this plan to households
            <Switch checked={isPublic} onCheckedChange={setIsPublic} disabled={plan.is_default} />
          </label>
          <ul className="divide-y rounded-md border" aria-label="Limits and features">
            {features.map((f) => (
              <li key={f.code} className="flex flex-wrap items-center gap-x-3 gap-y-2 px-3 py-2.5">
                <span className="min-w-0 flex-1 basis-40 text-sm">{f.label}</span>
                {f.kind === "limit" && (
                  <Input
                    aria-label={`${f.label} limit`}
                    inputMode="numeric"
                    placeholder="No limit"
                    value={f.limitText}
                    onChange={(e) => patch(f.code, { limitText: e.target.value.replace(/\D/g, "") })}
                    className="h-9 w-28"
                  />
                )}
                <Switch
                  aria-label={`${f.label} on`}
                  checked={f.enabled}
                  onCheckedChange={(v) => patch(f.code, { enabled: v })}
                />
              </li>
            ))}
          </ul>
          <InlineError error={m.error} />
        </DialogBody>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={() => m.mutate()} disabled={m.isPending || !name.trim()}>
            {m.isPending ? "Saving…" : "Save plan"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

// ---- Activity --------------------------------------------------------------------

const ACTOR: Record<string, string> = { USER: "", PLATFORM_ADMIN: "Staff", SYSTEM: "System" };

export function ActivityTab() {
  const [page, setPage] = useState(1);
  const log = useAdminQuery(["audit", page], () => adminApi.audit(page));
  return (
    <Section
      title="Platform activity"
      description="Logins, sign-ups and every Super Admin action. Household activity stays inside each household."
    >
      <Card className="overflow-hidden p-0">
        {log.isPending ? (
          <ListSkeleton />
        ) : log.isError ? (
          <ErrorState error={log.error} onRetry={() => log.refetch()} />
        ) : log.data.results.length === 0 ? (
          <EmptyState icon={Activity} title="Nothing here yet" />
        ) : (
          <DataTable
            caption="Platform activity"
            rows={log.data.results}
            rowKey={(r) => String(r.id)}
            columns={[
              { key: "when", header: "When", cell: (r) => <span className="whitespace-nowrap">{formatDateTime(r.created_at)}</span> },
              {
                key: "who",
                header: "Who",
                cell: (r) => (
                  <span className="break-all">
                    {r.actor_email ?? "–"} {ACTOR[r.actor_type] && <Badge variant="muted">{ACTOR[r.actor_type]}</Badge>}
                  </span>
                ),
              },
              { key: "what", header: "What", cell: (r) => activityLabel(r.action) },
              { key: "ip", header: "IP", hideBelow: "lg", cell: (r) => r.ip ?? "–" },
            ]}
            mobileRow={(r) => (
              <div className="flex flex-col gap-0.5 text-sm">
                <span className="font-medium">{activityLabel(r.action)}</span>
                <span className="text-xs break-all text-muted-foreground">
                  {r.actor_email ?? "–"} · {formatDateTime(r.created_at)}
                </span>
              </div>
            )}
          />
        )}
      </Card>
      <div className="flex items-center justify-end gap-2">
        <Button variant="outline" size="sm" disabled={page === 1} onClick={() => setPage(page - 1)}>
          <ChevronLeft aria-hidden /> Newer
        </Button>
        <span className="text-sm text-muted-foreground">Page {page}</span>
        <Button
          variant="outline"
          size="sm"
          disabled={(log.data?.results.length ?? 0) < 50}
          onClick={() => setPage(page + 1)}
        >
          Older <ChevronRight aria-hidden />
        </Button>
      </div>
    </Section>
  );
}

// ---- Upgrades ------------------------------------------------------------------------

const UPGRADE_BADGE: Record<AdminUpgradeRequest["status"], { text: string; variant: "info" | "success" | "muted" | "danger" }> = {
  PENDING: { text: "Waiting", variant: "info" },
  APPROVED: { text: "Approved", variant: "success" },
  DECLINED: { text: "Declined", variant: "danger" },
  CANCELLED: { text: "Cancelled", variant: "muted" },
};

export function UpgradesTab() {
  const [all, setAll] = useState(false);
  const list = useAdminQuery(["upgrades", all], () => adminApi.upgrades(all ? "ALL" : "PENDING"));
  const [deciding, setDeciding] = useState<{ row: AdminUpgradeRequest; kind: "approve" | "decline" } | null>(null);

  const actions = (r: AdminUpgradeRequest) =>
    r.status === "PENDING" ? (
      <div className="flex justify-end gap-2">
        <Button size="sm" onClick={() => setDeciding({ row: r, kind: "approve" })}>
          Approve
        </Button>
        <Button size="sm" variant="outline" onClick={() => setDeciding({ row: r, kind: "decline" })}>
          Decline
        </Button>
      </div>
    ) : (
      <span className="text-xs text-muted-foreground">{r.period_end ? `Until ${formatDate(r.period_end)}` : r.admin_note || "–"}</span>
    );

  return (
    <Section
      title="Upgrade requests"
      description="Families who asked for a paid plan. When their UPI or bank payment has arrived, approve it and the plan switches on at once."
      actions={
        <Button variant="outline" size="sm" onClick={() => setAll(!all)} aria-pressed={all}>
          {all ? "Show waiting only" : "Show all"}
        </Button>
      }
    >
      <Card className="overflow-hidden p-0">
        {list.isPending ? (
          <ListSkeleton />
        ) : list.isError ? (
          <ErrorState error={list.error} onRetry={() => list.refetch()} />
        ) : list.data.length === 0 ? (
          <EmptyState icon={CircleCheck} title={all ? "No requests yet" : "Nothing waiting"} description="New requests also arrive by email." />
        ) : (
          <DataTable
            caption="Upgrade requests"
            rows={list.data}
            rowKey={(r) => r.id}
            columns={[
              {
                key: "hh",
                header: "Household",
                cell: (r) => (
                  <span className="block min-w-0">
                    <span className="block font-semibold">{r.household_name}</span>
                    <span className="block text-xs text-muted-foreground">
                      {r.requested_by_name}
                      {r.contact_phone && ` · ${r.contact_phone}`}
                    </span>
                  </span>
                ),
              },
              { key: "plan", header: "Plan", cell: (r) => `${r.plan_name} · ${r.billing_period === "YEARLY" ? "yearly" : "monthly"}` },
              { key: "amt", header: "Amount", align: "right", cell: (r) => <span className="tabular-nums">₹{Number(r.amount).toLocaleString("en-IN")}</span> },
              { key: "when", header: "Asked", hideBelow: "lg", cell: (r) => formatDate(r.created_at) },
              { key: "status", header: "Status", cell: (r) => <Badge variant={UPGRADE_BADGE[r.status].variant}>{UPGRADE_BADGE[r.status].text}</Badge> },
              { key: "act", header: <span className="sr-only">Actions</span>, align: "right", cell: actions },
            ]}
            mobileRow={(r) => (
              <div className="flex flex-col gap-2">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="truncate font-semibold">{r.household_name}</div>
                    <div className="text-xs text-muted-foreground">
                      {r.plan_name} · {r.billing_period === "YEARLY" ? "yearly" : "monthly"} · ₹{Number(r.amount).toLocaleString("en-IN")}
                    </div>
                  </div>
                  <Badge variant={UPGRADE_BADGE[r.status].variant}>{UPGRADE_BADGE[r.status].text}</Badge>
                </div>
                {r.note && <p className="text-xs text-muted-foreground">“{r.note}”</p>}
                {actions(r)}
              </div>
            )}
          />
        )}
      </Card>
      {deciding && <DecideUpgradeDialog row={deciding.row} kind={deciding.kind} onClose={() => setDeciding(null)} />}
    </Section>
  );
}

function DecideUpgradeDialog({ row, kind, onClose }: { row: AdminUpgradeRequest; kind: "approve" | "decline"; onClose: () => void }) {
  const queryClient = useQueryClient();
  const [ref, setRef] = useState("");
  const [note, setNote] = useState("");
  const approve = kind === "approve";
  const m = useMutation({
    mutationFn: () =>
      approve
        ? adminApi.approveUpgrade(row.household_id, row.id, { payment_reference: ref.trim(), note: note.trim() })
        : adminApi.declineUpgrade(row.household_id, row.id, note.trim()),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin"] });
      onClose();
    },
  });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent size="sm">
        <form className="contents" onSubmit={(e) => { e.preventDefault(); m.mutate(); }}>
          <DialogHeader>
            <DialogTitle>{approve ? `Approve ${row.plan_name} for ${row.household_name}?` : `Decline ${row.household_name}'s request?`}</DialogTitle>
            <DialogDescription>
              {approve
                ? `Only after ₹${Number(row.amount).toLocaleString("en-IN")} has reached your account. ${row.plan_name} switches on for one ${row.billing_period === "YEARLY" ? "year" : "month"}.`
                : "The household Admin sees your reason."}
            </DialogDescription>
          </DialogHeader>
          <DialogBody className="flex flex-col gap-3">
            {approve && (
              <FormField id="up-ref" label="UPI / UTR reference" optional hint="From your bank or UPI app. Saved in the audit log.">
                <Input id="up-ref" value={ref} onChange={(e) => setRef(e.target.value)} maxLength={64} autoFocus />
              </FormField>
            )}
            <FormField id="up-note" label={approve ? "Note" : "Reason"} optional={approve}>
              <Input id="up-note" value={note} onChange={(e) => setNote(e.target.value)} maxLength={300} autoFocus={!approve} placeholder={approve ? "" : "Payment not received yet"} />
            </FormField>
            <InlineError error={m.error} />
          </DialogBody>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" variant={approve ? "default" : "destructive"} disabled={m.isPending || (!approve && !note.trim())}>
              {m.isPending ? "Working…" : approve ? "Payment received: approve" : "Decline"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
