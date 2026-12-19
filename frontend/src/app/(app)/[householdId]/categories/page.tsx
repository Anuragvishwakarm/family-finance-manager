"use client";

/**
 * Categories (expense and income, two levels) and payment methods.
 * Admins manage them; everyone else sees the list they pick from.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, ArchiveRestore, Pencil, Plus } from "lucide-react";
import { useState } from "react";

import { InlineError } from "@/components/error-text";
import { FormField, FormGrid } from "@/components/form-field";
import { PageHeader, Section } from "@/components/layout/page-header";
import { ErrorState, ListSkeleton } from "@/components/states";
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
import { Switch } from "@/components/ui/switch";
import { moneyApi, type Category, type Kind, type Nature, type PaymentMethod } from "@/lib/api";
import { useHousehold } from "@/lib/household";
import {
  categoryIcon,
  categoryTree,
  COLOUR_CHOICES,
  ICON_CHOICES,
  METHOD_TYPES,
  methodIcon,
  moneyKeys,
  type CategoryNode,
} from "@/lib/money";
import { cn } from "@/lib/utils";

type Editing = { category: Category | null; parent: CategoryNode | null; kind: Kind };

export default function CategoriesPage() {
  const { householdId, can } = useHousehold();
  const queryClient = useQueryClient();
  const [kind, setKind] = useState<Kind>("EXPENSE");
  const [showArchived, setShowArchived] = useState(false);
  const [editing, setEditing] = useState<Editing | null>(null);
  const [editingMethod, setEditingMethod] = useState<PaymentMethod | "new" | null>(null);
  const manage = can("category.manage");
  const manageMethods = can("payment_method.manage");

  const categories = useQuery({
    queryKey: moneyKeys.categories(householdId, true),
    queryFn: () => moneyApi.categories(householdId, { include_archived: true }),
  });
  const methods = useQuery({
    queryKey: moneyKeys.methods(householdId, true),
    queryFn: () => moneyApi.paymentMethods(householdId, true),
  });
  const refresh = () => queryClient.invalidateQueries({ queryKey: moneyKeys.all(householdId) });
  const archive = useMutation({
    mutationFn: ({ c, archived }: { c: Category; archived: boolean }) => moneyApi.archiveCategory(householdId, c.id, archived),
    onSuccess: refresh,
  });
  const toggleMethod = useMutation({
    mutationFn: (m: PaymentMethod) => moneyApi.updatePaymentMethod(householdId, m.id, { is_active: !m.is_active }),
    onSuccess: refresh,
  });

  const tree = categoryTree((categories.data ?? []).filter((c) => c.kind === kind)).filter(
    (c) => showArchived || !c.is_archived,
  );

  const rowActions = (c: Category, parent: CategoryNode | null) =>
    manage && (
      <span className="flex shrink-0 gap-1">
        {!parent && !c.is_archived && (
          <Button size="sm" variant="ghost" aria-label={`Add subcategory to ${c.name}`} onClick={() => setEditing({ category: null, parent: c as CategoryNode, kind })}>
            <Plus aria-hidden /> <span className="hidden sm:inline">Sub</span>
          </Button>
        )}
        <Button size="sm" variant="ghost" aria-label={`Rename ${c.name}`} onClick={() => setEditing({ category: c, parent, kind })}>
          <Pencil aria-hidden />
        </Button>
        {!c.is_system && !(parent?.is_archived) && (
          <Button
            size="sm"
            variant="ghost"
            aria-label={`${c.is_archived ? "Restore" : "Archive"} ${c.name}`}
            disabled={archive.isPending}
            onClick={() => archive.mutate({ c, archived: !c.is_archived })}
          >
            {c.is_archived ? <ArchiveRestore aria-hidden /> : <Archive aria-hidden />}
          </Button>
        )}
      </span>
    );

  return (
    <>
      <PageHeader
        title="Categories"
        description="The lists you pick from when adding income and expenses. Archived ones disappear from the lists but stay on old entries."
        actions={
          manage && (
            <Button onClick={() => setEditing({ category: null, parent: null, kind })}>
              <Plus aria-hidden /> Add category
            </Button>
          )
        }
      />

      <Section
        title={kind === "EXPENSE" ? "Expense categories" : "Income categories"}
        actions={
          <div className="flex flex-wrap items-center gap-3">
            <div className="inline-flex rounded-md border bg-card p-1" role="tablist" aria-label="Category kind">
              {(["EXPENSE", "INCOME"] as Kind[]).map((k) => (
                <button
                  key={k}
                  role="tab"
                  aria-selected={kind === k}
                  className={cn(
                    "min-h-9 rounded px-3 text-sm font-semibold transition-colors focus-visible:ring-[3px] focus-visible:ring-ring/40 focus-visible:outline-none",
                    kind === k ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground",
                  )}
                  onClick={() => setKind(k)}
                >
                  {k === "EXPENSE" ? "Expenses" : "Income"}
                </button>
              ))}
            </div>
            <Checkbox id="show-archived" label="Show archived" checked={showArchived} onChange={(e) => setShowArchived(e.target.checked)} />
          </div>
        }
      >
        <Card className="overflow-hidden">
          {categories.isPending ? (
            <ListSkeleton />
          ) : categories.isError ? (
            <div className="p-4 sm:p-5">
              <ErrorState error={categories.error} onRetry={() => categories.refetch()} />
            </div>
          ) : (
            <ul className="divide-y">
              {tree.map((c) => {
                const Icon = categoryIcon(c.icon);
                const children = c.children.filter((s) => showArchived || !s.is_archived);
                return (
                  <li key={c.id} className={cn(c.is_archived && "bg-muted/40")}>
                    <div className="flex items-center gap-3 px-4 py-3 sm:px-5">
                      <span className="flex size-9 shrink-0 items-center justify-center rounded-md bg-muted" aria-hidden>
                        <Icon className="size-[18px]" style={{ color: c.colour || undefined }} />
                      </span>
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                          <span className={cn("font-semibold", c.is_archived && "text-muted-foreground line-through")}>{c.name}</span>
                          {kind === "EXPENSE" && (
                            <Badge variant={c.default_nature === "EXTRA" ? "warning" : "muted"}>
                              {c.default_nature === "EXTRA" ? "Extra" : "Regular"}
                            </Badge>
                          )}
                          {c.is_system && <Badge variant="info">Used by the app</Badge>}
                          {c.is_archived && <Badge variant="muted">Archived</Badge>}
                        </div>
                        {children.length > 0 && (
                          <p className="mt-0.5 truncate text-xs text-muted-foreground">
                            {children.length} {children.length === 1 ? "subcategory" : "subcategories"}
                          </p>
                        )}
                      </div>
                      {rowActions(c, null)}
                    </div>
                    {children.length > 0 && (
                      <ul className="border-t border-dashed pb-1">
                        {children.map((s) => (
                          <li key={s.id} className="flex items-center gap-3 py-1.5 pr-4 pl-16 sm:pr-5 sm:pl-[4.25rem]">
                            <span className={cn("min-w-0 flex-1 truncate text-sm", s.is_archived && "text-muted-foreground line-through")}>
                              {s.name}
                            </span>
                            {s.is_archived && <Badge variant="muted">Archived</Badge>}
                            {rowActions(s, c)}
                          </li>
                        ))}
                      </ul>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
          {archive.error ? (
            <div className="border-t p-4">
              <InlineError error={archive.error} />
            </div>
          ) : null}
        </Card>
      </Section>

      <Section
        title="Payment methods"
        description="How money is paid or received. Turned-off methods stay on old entries."
        actions={
          manageMethods && (
            <Button variant="outline" onClick={() => setEditingMethod("new")}>
              <Plus aria-hidden /> Add method
            </Button>
          )
        }
      >
        <Card className="overflow-hidden">
          {methods.isPending ? (
            <ListSkeleton rows={3} />
          ) : methods.isError ? (
            <div className="p-4 sm:p-5">
              <ErrorState error={methods.error} onRetry={() => methods.refetch()} />
            </div>
          ) : (
            <ul className="grid-auto-fit divide-y [--min:18rem] sm:divide-y-0">
              {methods.data.map((m) => {
                const Icon = methodIcon(m.type);
                return (
                  <li key={m.id} className="flex items-center gap-3 px-4 py-3 sm:border-b sm:px-5">
                    <span className="flex size-9 shrink-0 items-center justify-center rounded-md bg-accent text-primary" aria-hidden>
                      <Icon className="size-[18px]" />
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className={cn("truncate font-semibold", !m.is_active && "text-muted-foreground")}>{m.label}</div>
                      <div className="text-xs text-muted-foreground">
                        {METHOD_TYPES.find((t) => t.value === m.type)?.label}
                        {!m.is_active && " · turned off"}
                      </div>
                    </div>
                    {manageMethods && (
                      <>
                        <Button size="sm" variant="ghost" aria-label={`Rename ${m.label}`} onClick={() => setEditingMethod(m)}>
                          <Pencil aria-hidden />
                        </Button>
                        <Switch
                          checked={m.is_active}
                          aria-label={`${m.label} is ${m.is_active ? "on" : "off"}`}
                          disabled={toggleMethod.isPending}
                          onCheckedChange={() => toggleMethod.mutate(m)}
                        />
                      </>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </Card>
      </Section>

      <Dialog open={editing !== null} onOpenChange={(open) => !open && setEditing(null)}>
        {editing && (
          <CategoryForm
            key={editing.category?.id ?? `new-${editing.parent?.id ?? editing.kind}`}
            editing={editing}
            onDone={() => {
              setEditing(null);
              refresh();
            }}
          />
        )}
      </Dialog>
      <Dialog open={editingMethod !== null} onOpenChange={(open) => !open && setEditingMethod(null)}>
        {editingMethod && (
          <MethodForm
            key={editingMethod === "new" ? "new" : editingMethod.id}
            method={editingMethod === "new" ? null : editingMethod}
            onDone={() => {
              setEditingMethod(null);
              refresh();
            }}
          />
        )}
      </Dialog>
    </>
  );
}

function CategoryForm({ editing, onDone }: { editing: Editing; onDone: () => void }) {
  const { householdId } = useHousehold();
  const { category, parent, kind } = editing;
  const isSub = Boolean(parent);
  const [name, setName] = useState(category?.name ?? "");
  const [nature, setNature] = useState<Nature>(category?.default_nature ?? parent?.default_nature ?? "REGULAR");
  const [icon, setIcon] = useState(category?.icon || "shopping-basket");
  const [colour, setColour] = useState(category?.colour || COLOUR_CHOICES[0]);
  const save = useMutation({
    mutationFn: () => {
      const body = { name, default_nature: nature, ...(!isSub && { icon, colour }) };
      return category
        ? moneyApi.updateCategory(householdId, category.id, body)
        : moneyApi.addCategory(householdId, { ...body, kind, parent_id: parent?.id ?? null });
    },
    onSuccess: onDone,
  });
  const title = category ? `Rename ${category.name}` : isSub ? `New subcategory of ${parent!.name}` : `New ${kind === "INCOME" ? "income" : "expense"} category`;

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
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>
            {isSub ? "Subcategories help you see where money in a category goes." : "Pick a name, and an icon and colour to spot it quickly."}
          </DialogDescription>
        </DialogHeader>
        <DialogBody className="flex flex-col gap-4">
          <FormGrid>
            <FormField id="cat-name" label="Name">
              <Input id="cat-name" required maxLength={60} autoFocus value={name} onChange={(e) => setName(e.target.value)} placeholder={isSub ? "Atta and rice" : "Pets"} />
            </FormField>
            {kind === "EXPENSE" && (
              <FormField id="cat-nature" label="Usually" hint="Used as the default when someone adds an expense here.">
                <NativeSelect id="cat-nature" value={nature} onChange={(e) => setNature(e.target.value as Nature)}>
                  <option value="REGULAR">Regular (monthly needs)</option>
                  <option value="EXTRA">Extra (one-off, treats)</option>
                </NativeSelect>
              </FormField>
            )}
          </FormGrid>
          {!isSub && (
            <>
              <fieldset className="flex flex-col gap-2">
                <legend className="mb-1 text-sm font-medium">Icon</legend>
                <div className="flex flex-wrap gap-1.5">
                  {ICON_CHOICES.map((name) => {
                    const Icon = categoryIcon(name);
                    return (
                      <button
                        type="button"
                        key={name}
                        aria-label={name.replace(/-/g, " ")}
                        aria-pressed={icon === name}
                        onClick={() => setIcon(name)}
                        className={cn(
                          "flex size-10 items-center justify-center rounded-md border transition-colors focus-visible:ring-[3px] focus-visible:ring-ring/40 focus-visible:outline-none",
                          icon === name ? "border-primary bg-accent" : "hover:bg-muted",
                        )}
                      >
                        <Icon className="size-[18px]" style={{ color: colour }} aria-hidden />
                      </button>
                    );
                  })}
                </div>
              </fieldset>
              <fieldset className="flex flex-col gap-2">
                <legend className="mb-1 text-sm font-medium">Colour</legend>
                <div className="flex flex-wrap gap-2">
                  {COLOUR_CHOICES.map((c) => (
                    <button
                      type="button"
                      key={c}
                      aria-label={`Colour ${c}`}
                      aria-pressed={colour === c}
                      onClick={() => setColour(c)}
                      className={cn(
                        "size-9 rounded-full ring-offset-2 transition-shadow focus-visible:ring-[3px] focus-visible:ring-ring/40 focus-visible:outline-none",
                        colour === c && "ring-2 ring-foreground",
                      )}
                      style={{ backgroundColor: c }}
                    />
                  ))}
                </div>
              </fieldset>
            </>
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

function MethodForm({ method, onDone }: { method: PaymentMethod | null; onDone: () => void }) {
  const { householdId } = useHousehold();
  const [type, setType] = useState(method?.type ?? "UPI");
  const [label, setLabel] = useState(method?.label ?? "");
  const save = useMutation({
    mutationFn: () =>
      method
        ? moneyApi.updatePaymentMethod(householdId, method.id, { type, label })
        : moneyApi.addPaymentMethod(householdId, { type, label }),
    onSuccess: onDone,
  });
  return (
    <DialogContent size="sm">
      <form
        className="flex min-h-0 flex-1 flex-col"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate();
        }}
      >
        <DialogHeader>
          <DialogTitle>{method ? `Edit ${method.label}` : "Add a payment method"}</DialogTitle>
          <DialogDescription>For example &quot;HDFC UPI&quot; or &quot;SBI credit card&quot;.</DialogDescription>
        </DialogHeader>
        <DialogBody className="flex flex-col gap-4">
          <FormField id="method-type" label="Type">
            <NativeSelect id="method-type" value={type} onChange={(e) => setType(e.target.value as PaymentMethod["type"])}>
              {METHOD_TYPES.map((t) => (
                <option key={t.value} value={t.value}>
                  {t.label}
                </option>
              ))}
            </NativeSelect>
          </FormField>
          <FormField id="method-label" label="Name">
            <Input id="method-label" required maxLength={60} value={label} onChange={(e) => setLabel(e.target.value)} placeholder="HDFC UPI" />
          </FormField>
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
