/**
 * Small helpers shared by every money screen: rupee formatting, dates in the
 * household's time zone, the category tree, and icons for categories and
 * payment methods.
 */
import {
  Banknote,
  Briefcase,
  Building2,
  Car,
  CircleEllipsis,
  Clapperboard,
  CreditCard,
  FileText,
  Gift,
  GraduationCap,
  Hammer,
  HandHelping,
  HeartPulse,
  House,
  KeyRound,
  Landmark,
  Laptop,
  Percent,
  Plane,
  PlugZap,
  ReceiptIndianRupee,
  Shield,
  ShoppingBag,
  ShoppingBasket,
  Smartphone,
  Sparkles,
  Store,
  Tag,
  Utensils,
  Wallet,
  type LucideIcon,
} from "lucide-react";

import type { Category, PaymentMethodType, Txn } from "@/lib/api";

const inr = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 2 });
const inrWhole = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 });
const inrCompact = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  notation: "compact",
  maximumFractionDigits: 1,
});

/** ₹1,23,456.50 (Indian digit grouping). Whole rupees drop the ".00". */
export function formatINR(value: string | number | null | undefined, { whole = false } = {}) {
  const n = Number(value ?? 0);
  if (whole || Number.isInteger(n)) return inrWhole.format(n);
  return inr.format(n);
}

/** ₹1.2L, ₹3.4Cr: for chart axes where space is tight. */
export function formatINRCompact(value: number) {
  return inrCompact.format(value);
}

/** Today's date as YYYY-MM-DD in India, whatever the device clock's zone. */
export function todayISO(timeZone = "Asia/Kolkata") {
  return new Intl.DateTimeFormat("en-CA", { timeZone, year: "numeric", month: "2-digit", day: "2-digit" }).format(
    new Date(),
  );
}

export function monthRange(iso: string) {
  const [y, m] = iso.split("-").map(Number);
  const last = new Date(Date.UTC(y, m, 0)).getUTCDate();
  const mm = String(m).padStart(2, "0");
  return { from: `${y}-${mm}-01`, to: `${y}-${mm}-${String(last).padStart(2, "0")}` };
}

export function shiftMonth(iso: string, delta: number) {
  const [y, m] = iso.split("-").map(Number);
  const index = y * 12 + (m - 1) + delta;
  return `${Math.floor(index / 12)}-${String((index % 12) + 1).padStart(2, "0")}-01`;
}

export function monthLabel(iso: string, style: "long" | "short" = "long") {
  const [y, m] = iso.split("-").map(Number);
  return new Intl.DateTimeFormat("en-IN", { month: style, year: "numeric", timeZone: "UTC" }).format(
    new Date(Date.UTC(y, m - 1, 1)),
  );
}

/** "16 Dec" for this year, "16 Dec 2025" otherwise. Dates are plain YYYY-MM-DD. */
export function shortDate(iso: string) {
  const [y, m, d] = iso.split("-").map(Number);
  const thisYear = Number(todayISO().slice(0, 4)) === y;
  return new Intl.DateTimeFormat("en-IN", {
    day: "numeric",
    month: "short",
    ...(thisYear ? {} : { year: "numeric" }),
    timeZone: "UTC",
  }).format(new Date(Date.UTC(y, m - 1, d)));
}

export function newIdempotencyKey() {
  return typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

// ---- Categories --------------------------------------------------------------

export type CategoryNode = Category & { children: Category[] };

/** Flat list from the API -> top-level categories with their subcategories. */
export function categoryTree(rows: Category[]): CategoryNode[] {
  const parents = rows.filter((c) => !c.parent_id).map((c) => ({ ...c, children: [] as Category[] }));
  const byId = new Map(parents.map((p) => [p.id, p]));
  for (const row of rows) if (row.parent_id) byId.get(row.parent_id)?.children.push(row);
  return parents;
}

const CATEGORY_ICONS: Record<string, LucideIcon> = {
  "shopping-basket": ShoppingBasket,
  house: House,
  "plug-zap": PlugZap,
  car: Car,
  "graduation-cap": GraduationCap,
  "heart-pulse": HeartPulse,
  "hand-helping": HandHelping,
  shield: Shield,
  utensils: Utensils,
  "shopping-bag": ShoppingBag,
  gift: Gift,
  clapperboard: Clapperboard,
  plane: Plane,
  sparkles: Sparkles,
  landmark: Landmark,
  "receipt-indian-rupee": ReceiptIndianRupee,
  "circle-ellipsis": CircleEllipsis,
  briefcase: Briefcase,
  store: Store,
  laptop: Laptop,
  "key-round": KeyRound,
  percent: Percent,
  hammer: Hammer,
};

export function categoryIcon(name: string | undefined): LucideIcon {
  return (name && CATEGORY_ICONS[name]) || Tag;
}

/** Icons offered when someone adds their own category. */
export const ICON_CHOICES = Object.keys(CATEGORY_ICONS);

export const COLOUR_CHOICES = [
  "#0F766E",
  "#16A34A",
  "#0891B2",
  "#2563EB",
  "#7C3AED",
  "#C026D3",
  "#DB2777",
  "#DC2626",
  "#EA580C",
  "#D97706",
  "#475569",
];

// ---- Payment methods ---------------------------------------------------------

export const METHOD_TYPES: { value: PaymentMethodType; label: string }[] = [
  { value: "CASH", label: "Cash" },
  { value: "UPI", label: "UPI" },
  { value: "DEBIT_CARD", label: "Debit card" },
  { value: "CREDIT_CARD", label: "Credit card" },
  { value: "NET_BANKING", label: "Net banking" },
  { value: "NEFT", label: "NEFT" },
  { value: "IMPS", label: "IMPS" },
  { value: "RTGS", label: "RTGS" },
  { value: "CHEQUE", label: "Cheque" },
  { value: "WALLET", label: "Wallet" },
  { value: "OTHER", label: "Other" },
];

const METHOD_ICONS: Partial<Record<PaymentMethodType, LucideIcon>> = {
  CASH: Banknote,
  UPI: Smartphone,
  DEBIT_CARD: CreditCard,
  CREDIT_CARD: CreditCard,
  NET_BANKING: Building2,
  NEFT: Building2,
  IMPS: Building2,
  RTGS: Building2,
  CHEQUE: FileText,
  WALLET: Wallet,
};

export function methodIcon(type: PaymentMethodType | undefined): LucideIcon {
  return (type && METHOD_ICONS[type]) || CircleEllipsis;
}

/** What a ledger row is called in lists. Loan rows have no category. */
export const FLOW_LABELS: Record<string, string> = {
  INCOME: "Income",
  EXPENSE: "Expense",
  LOAN_PRINCIPAL: "Loan repaid",
  LOAN_RECEIVED: "Loan received",
  SUPPORT_IN: "Money received from family",
  SUPPORT_OUT: "Money sent to family",
};

export function txnLabel(t: Pick<Txn, "category" | "flow_class">) {
  return t.category?.name ?? FLOW_LABELS[t.flow_class] ?? t.flow_class;
}

export const moneyKeys = {
  all: (id: string) => ["household", id, "money"] as const,
  categories: (id: string, archived = false) => ["household", id, "money", "categories", archived] as const,
  methods: (id: string, inactive = false) => ["household", id, "money", "methods", inactive] as const,
  list: (id: string, kind: string, filters: object) => ["household", id, "money", "list", kind, filters] as const,
  summary: (id: string, from: string, to: string) => ["household", id, "money", "summary", from, to] as const,
  breakdown: (id: string, from: string, to: string) => ["household", id, "money", "breakdown", from, to] as const,
  trend: (id: string) => ["household", id, "money", "trend"] as const,
  bills: (id: string, month: string, status: string) => ["household", id, "money", "bills", month, status] as const,
  billAccounts: (id: string) => ["household", id, "money", "bill-accounts"] as const,
  billSummary: (id: string) => ["household", id, "money", "bill-summary"] as const,
  budget: (id: string, type: string, date: string) => ["household", id, "money", "budget", type, date] as const,
  budgetCompare: (id: string) => ["household", id, "money", "budget-compare"] as const,
  notifications: (id: string) => ["household", id, "money", "notifications"] as const,
  loans: (id: string) => ["household", id, "money", "loans"] as const,
  loan: (id: string, loanId: string) => ["household", id, "money", "loans", loanId] as const,
  loanSchedule: (id: string, loanId: string, all: boolean) =>
    ["household", id, "money", "loans", loanId, "schedule", all] as const,
  loanSummary: (id: string) => ["household", id, "money", "loan-summary"] as const,
  projects: (id: string, status: string) => ["household", id, "money", "projects", status] as const,
  project: (id: string, projectId: string) => ["household", id, "money", "project", projectId] as const,
  contractors: (id: string) => ["household", id, "money", "contractors"] as const,
  supportSummary: (id: string, from: string, to: string) => ["household", id, "money", "support-summary", from, to] as const,
  contributors: (id: string) => ["household", id, "money", "contributors"] as const,
  transfers: (id: string, filters: object) => ["household", id, "money", "transfers", filters] as const,
  reportCatalog: (id: string) => ["household", id, "money", "reports"] as const,
  report: (id: string, key: string, params: object) => ["household", id, "money", "reports", key, params] as const,
  exports: (id: string) => ["household", id, "money", "exports"] as const,
  rules: (id: string) => ["household", id, "money", "recurring-rules"] as const,
  upcoming: (id: string) => ["household", id, "money", "upcoming"] as const,
  accounts: (id: string, archived = false) => ["household", id, "money", "accounts", archived] as const,
  accountsSummary: (id: string) => ["household", id, "money", "accounts-summary"] as const,
  account: (id: string, accountId: string) => ["household", id, "money", "account", accountId] as const,
  statement: (id: string, accountId: string, from: string, to: string) =>
    ["household", id, "money", "account", accountId, "statement", from, to] as const,
};
