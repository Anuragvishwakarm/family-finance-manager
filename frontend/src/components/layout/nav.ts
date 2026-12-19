/**
 * Everything in the sidebar, in one list. A link only shows if you have its
 * permission (the API would refuse the page anyway). Items marked `soon` are
 * modules on the roadmap: they appear greyed out and are not links yet.
 */
import {
  ArrowLeftRight,
  ChartColumn,
  Hammer,
  HandCoins,
  CircleUser,
  Crown,
  HeartHandshake,
  Landmark,
  History,
  LayoutDashboard,
  PiggyBank,
  Repeat,
  Zap,
  ReceiptText,
  Settings,
  ShieldCheck,
  Tags,
  TrendingUp,
  Users,
  Wallet,
  type LucideIcon,
} from "lucide-react";

export type NavItem = {
  href: string; // relative to /<householdId>
  label: string;
  icon: LucideIcon;
  permission?: string;
  soon?: boolean;
};

export type NavGroup = { label: string; items: NavItem[] };

export const NAV: NavGroup[] = [
  {
    label: "Overview",
    items: [{ href: "", label: "Dashboard", icon: LayoutDashboard, permission: "household.view" }],
  },
  {
    label: "Money",
    items: [
      { href: "/income", label: "Income", icon: TrendingUp, permission: "income.view" },
      { href: "/expenses", label: "Expenses", icon: ReceiptText, permission: "expense.view" },
      { href: "/transactions", label: "Transactions", icon: ArrowLeftRight, permission: "dashboard.view" },
      { href: "/accounts", label: "Accounts", icon: Wallet, permission: "account.view" },
      { href: "/categories", label: "Categories", icon: Tags, permission: "household.view" },
      { href: "/recurring", label: "Repeating", icon: Repeat, permission: "recurring.confirm" },
      { href: "/bills", label: "Bills", icon: Zap, permission: "bill.view" },
      { href: "/budgets", label: "Budgets", icon: PiggyBank, permission: "budget.view" },
      { href: "/loans", label: "Loans & EMI", icon: Landmark, permission: "loan.view" },
      { href: "/projects", label: "Home projects", icon: Hammer, permission: "project.view" },
      { href: "/support", label: "Family support", icon: HandCoins, permission: "support.view" },
      { href: "/reports", label: "Reports", icon: ChartColumn, permission: "report.view" },
    ],
  },
  {
    label: "Household",
    items: [
      { href: "/members", label: "Members", icon: Users, permission: "member.view" },
      { href: "/people", label: "Family people", icon: HeartHandshake, permission: "household.view" },
      { href: "/roles", label: "Roles", icon: ShieldCheck, permission: "member.permissions" },
      { href: "/activity", label: "Activity", icon: History, permission: "audit.view" },
      { href: "/plans", label: "Plans & pricing", icon: Crown, permission: "household.view" },
      { href: "/settings", label: "Settings", icon: Settings, permission: "household.view" },
    ],
  },
  {
    label: "Account",
    items: [{ href: "/profile", label: "My profile", icon: CircleUser }],
  },
];

export function visibleNav(can: (code: string) => boolean): NavGroup[] {
  return NAV.map((group) => ({
    ...group,
    items: group.items.filter((item) => item.soon || !item.permission || can(item.permission)),
  })).filter((group) => group.items.length > 0);
}

export function isActive(pathname: string, base: string, href: string) {
  const full = `${base}${href}`;
  return href === "" ? pathname === base : pathname === full || pathname.startsWith(`${full}/`);
}
