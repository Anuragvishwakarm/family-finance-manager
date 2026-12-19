"use client";

/**
 * One screen for Income, Expenses and the combined Transactions list:
 * a month switcher, search and filters, the list, and add / edit / void.
 */
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, Lock, Pencil, Plus, Search, Undo2 } from "lucide-react";
import { useState } from "react";

import { ConfirmDialog } from "@/components/confirm-dialog";
import { DataTable } from "@/components/data-table";
import { PageHeader } from "@/components/layout/page-header";
import { TxnFormDialog } from "@/components/money/txn-form";
import { EmptyState, ErrorState, ListSkeleton } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/select";
import { moneyApi, type LedgerKind, type Txn } from "@/lib/api";
import { useHousehold } from "@/lib/household";
import {
  categoryIcon,
  categoryTree,
  formatINR,
  methodIcon,
  monthLabel,
  monthRange,
  moneyKeys,
  shiftMonth,
  shortDate,
  todayISO,
  FLOW_LABELS,
  txnLabel,
} from "@/lib/money";
import { cn } from "@/lib/utils";

const COPY = {
  income: {
    title: "Income",
    description: "Money that came in: salary, business, rent received and more.",
    add: "Add income",
    empty: "No income this month",
    emptyHint: "Add salary or any other money the family received.",
  },
  expenses: {
    title: "Expenses",
    description: "Everything the family spent. Quick to add, easy to find later.",
    add: "Add expense",
    empty: "No expenses this month",
    emptyHint: "Add today's milk, groceries or a bill you paid.",
  },
  transactions: {
    title: "Transactions",
    description: "Income and expenses together, newest first.",
    add: "Add expense",
    empty: "Nothing recorded this month",
    emptyHint: "Income and expenses you add will appear here.",
  },
} as const;

const kindOf = (t: Txn): LedgerKind => (t.flow_class === "INCOME" ? "income" : "expenses");

export function LedgerPage({ kind }: { kind: LedgerKind | "transactions" }) {
  const { householdId, household, can } = useHousehold();
  const queryClient = useQueryClient();
  const copy = COPY[kind];

  const [month, setMonth] = useState(() => monthRange(todayISO(household?.timezone)).from);
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [showVoid, setShowVoid] = useState(false);
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<{ kind: LedgerKind; txn: Txn | null } | null>(null);

  const range = monthRange(month);
  const filters = { ...range, q: search.trim(), category, include_void: showVoid, page };
  const list = useQuery({
    queryKey: moneyKeys.list(householdId, kind, filters),
    queryFn: () => moneyApi.list(householdId, kind, filters),
    placeholderData: keepPreviousData,
  });
  const categories = useQuery({
    queryKey: [...moneyKeys.categories(householdId), kind],
    queryFn: () =>
      moneyApi.categories(householdId, kind === "transactions" ? {} : { kind: kind === "income" ? "INCOME" : "EXPENSE" }),
  });

  const canAddExpense = can("expense.add");
  const canAddIncome = can("income.add");
  const reset = (fn: () => void) => {
    fn();
    setPage(1);
  };

  const voidTxn = useMutation({
    mutationFn: (t: Txn) => moneyApi.void(householdId, kindOf(t), t.id, ""),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: moneyKeys.all(householdId) }),
  });

  const addButtons = (
    <>
      {(kind === "income" || kind === "transactions") && canAddIncome && (
        <Button variant={kind === "transactions" ? "outline" : "default"} onClick={() => setEditing({ kind: "income", txn: null })}>
          <Plus aria-hidden /> Add income
        </Button>
      )}
      {(kind === "expenses" || kind === "transactions") && canAddExpense && (
        <Button onClick={() => setEditing({ kind: "expenses", txn: null })}>
          <Plus aria-hidden /> Add expense
        </Button>
      )}
    </>
  );

  const amount = (t: Txn) => (
    <span
      className={cn(
        "font-semibold whitespace-nowrap tabular-nums",
        t.is_void && "text-subtle-foreground line-through",
        !t.is_void && t.direction === 1 && "text-success",
      )}
    >
      {t.direction === 1 ? "+" : "−"}
      {formatINR(t.amount)}
    </span>
  );

  const categoryCell = (t: Txn, mobile = false) => {
    const Icon = categoryIcon(t.category?.icon ?? "landmark");
    const second = mobile ? [t.subcategory?.name, t.description].filter(Boolean).join(" · ") : t.description;
    return (
      <span className="flex min-w-0 items-center gap-3">
        <span
          className="flex size-9 shrink-0 items-center justify-center rounded-md bg-muted text-foreground"
          aria-hidden
        >
          <Icon className="size-[18px]" style={{ color: t.category?.colour || undefined }} />
        </span>
        <span className="min-w-0">
          <span className="block truncate font-semibold">
            {txnLabel(t)}
            {!mobile && t.subcategory && <span className="font-normal text-muted-foreground"> · {t.subcategory.name}</span>}
          </span>
          {second && <span className="block truncate text-xs text-muted-foreground">{second}</span>}
        </span>
      </span>
    );
  };

  const tags = (t: Txn) => (
    <span className="flex flex-wrap gap-1">
      {t.is_void && <Badge variant="danger">Voided</Badge>}
      {t.scope === "PERSONAL" && (
        <Badge variant="info">
          <Lock className="size-3" aria-hidden /> Personal
        </Badge>
      )}
      {t.nature === "EXTRA" && <Badge variant="warning">Extra</Badge>}
      {kind === "transactions" && <Badge variant="muted">{FLOW_LABELS[t.flow_class] ?? t.flow_class}</Badge>}
    </span>
  );

  const actions = (t: Txn) =>
    t.can_edit && (
      <span className="flex justify-end gap-1">
        <Button size="sm" variant="outline" onClick={() => setEditing({ kind: kindOf(t), txn: t })} aria-label={`Edit ${txnLabel(t)} ${formatINR(t.amount)}`}>
          <Pencil aria-hidden /> <span className="hidden @4xl/table:inline">Edit</span>
        </Button>
        <ConfirmDialog
          trigger={
            <Button size="sm" variant="ghost" aria-label={`Void ${txnLabel(t)} ${formatINR(t.amount)}`}>
              <Undo2 aria-hidden />
            </Button>
          }
          title="Void this entry?"
          description={`${txnLabel(t)}, ${formatINR(t.amount)} on ${shortDate(t.txn_date)}. It stops counting in totals but stays in history, marked as voided. This cannot be undone.`}
          confirmLabel="Void entry"
          pendingLabel="Voiding…"
          isPending={voidTxn.isPending}
          error={voidTxn.error}
          onConfirm={() => voidTxn.mutate(t)}
        />
      </span>
    );

  const tree = categoryTree(categories.data ?? []);
  const total = list.data?.total_amount;

  return (
    <>
      <PageHeader title={copy.title} description={copy.description} actions={addButtons} />

      <Card className="flex flex-col gap-3 p-3 sm:p-4">
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-1" role="group" aria-label="Month">
            <Button size="icon-sm" variant="outline" aria-label="Previous month" onClick={() => reset(() => setMonth(shiftMonth(month, -1)))}>
              <ChevronLeft aria-hidden />
            </Button>
            <span className="min-w-36 text-center font-heading text-sm font-semibold" aria-live="polite">
              {monthLabel(month)}
            </span>
            <Button size="icon-sm" variant="outline" aria-label="Next month" onClick={() => reset(() => setMonth(shiftMonth(month, 1)))}>
              <ChevronRight aria-hidden />
            </Button>
          </div>
          <div className="relative min-w-48 flex-1">
            <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-subtle-foreground" aria-hidden />
            <Input
              type="search"
              aria-label="Search notes and reference numbers"
              placeholder="Search notes or UPI ref"
              className="pl-9"
              value={search}
              onChange={(e) => reset(() => setSearch(e.target.value))}
            />
          </div>
          <div className="w-full sm:w-52">
          <NativeSelect
            aria-label="Category"
            value={category}
            onChange={(e) => reset(() => setCategory(e.target.value))}
          >
            <option value="">All categories</option>
            {tree.map((c) => (
              <optgroup key={c.id} label={kind === "transactions" ? `${c.name} (${c.kind === "INCOME" ? "income" : "expense"})` : c.name}>
                <option value={c.id}>All {c.name}</option>
                {c.children.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </optgroup>
            ))}
          </NativeSelect>
          </div>
          <Checkbox id="show-void" label="Show voided" checked={showVoid} onChange={(e) => reset(() => setShowVoid(e.target.checked))} />
        </div>
        {list.data && kind !== "transactions" && (
          <p className="text-sm text-muted-foreground" aria-live="polite">
            <span className="font-heading text-base font-semibold text-foreground tabular-nums">{formatINR(total)}</span> in{" "}
            {list.data.count} {list.data.count === 1 ? "entry" : "entries"}
            {showVoid && " (voided entries not counted)"}
          </p>
        )}
      </Card>

      <Card className="overflow-hidden">
        {list.isPending ? (
          <ListSkeleton />
        ) : list.isError ? (
          <div className="p-4 sm:p-5">
            <ErrorState error={list.error} onRetry={() => list.refetch()} />
          </div>
        ) : list.data.results.length === 0 ? (
          <EmptyState
            title={search || category ? "Nothing matches these filters" : copy.empty}
            description={search || category ? "Try another search or category." : copy.emptyHint}
            action={!search && !category && <div className="flex flex-wrap justify-center gap-2">{addButtons}</div>}
          />
        ) : (
          <DataTable
            caption={`${copy.title}, ${monthLabel(month)}`}
            rows={list.data.results}
            rowKey={(t) => t.id}
            columns={[
              { key: "category", header: "Category", cell: (t) => categoryCell(t) },
              { key: "date", header: "Date", cell: (t) => <span className="whitespace-nowrap">{shortDate(t.txn_date)}</span> },
              {
                key: "method",
                header: kind === "income" ? "Received in" : "Paid with",
                hideBelow: "md",
                cell: (t) => {
                  if (!t.payment_method) return <span className="text-subtle-foreground">—</span>;
                  const Icon = methodIcon(t.payment_method.type);
                  return (
                    <span className="flex items-center gap-1.5 whitespace-nowrap">
                      <Icon className="size-4 text-muted-foreground" aria-hidden /> {t.payment_method.name}
                    </span>
                  );
                },
              },
              {
                key: "by",
                header: "Added by",
                hideBelow: "lg",
                cell: (t) => (
                  <span className="text-muted-foreground">
                    {t.paid_by_person ? `${t.paid_by_person.name} · ` : ""}
                    {t.created_by_name ?? "—"}
                  </span>
                ),
              },
              { key: "tags", header: <span className="sr-only">Tags</span>, hideBelow: "md", cell: tags },
              { key: "amount", header: "Amount", align: "right", cell: amount },
              { key: "actions", header: <span className="sr-only">Actions</span>, align: "right", cell: (t) => actions(t) },
            ]}
            mobileRow={(t) => (
              <div className="flex items-start gap-3">
                <div className="min-w-0 flex-1">
                  {categoryCell(t, true)}
                  <div className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1 pl-12 text-xs text-muted-foreground">
                    <span>{shortDate(t.txn_date)}</span>
                    {t.payment_method && <span>· {t.payment_method.name}</span>}
                    {tags(t)}
                  </div>
                </div>
                <div className="flex flex-col items-end gap-1">
                  {amount(t)}
                  {actions(t)}
                </div>
              </div>
            )}
            footer={
              (list.data.next || page > 1) && (
                <div className="flex items-center justify-between gap-2 border-t px-4 py-3 sm:px-5">
                  <Button variant="outline" size="sm" disabled={page === 1 || list.isFetching} onClick={() => setPage(page - 1)}>
                    <ChevronLeft aria-hidden /> Newer
                  </Button>
                  <span className="text-xs text-muted-foreground">Page {page}</span>
                  <Button variant="outline" size="sm" disabled={!list.data.next || list.isFetching} onClick={() => setPage(page + 1)}>
                    Older <ChevronRight aria-hidden />
                  </Button>
                </div>
              )
            }
          />
        )}
      </Card>

      <Dialog open={editing !== null} onOpenChange={(open) => !open && setEditing(null)}>
        {editing && (
          <TxnFormDialog
            key={editing.txn?.id ?? `new-${editing.kind}`}
            kind={editing.kind}
            txn={editing.txn}
            onDone={() => setEditing(null)}
          />
        )}
      </Dialog>
    </>
  );
}
