import type { PermissionInfo } from "@/lib/api";

const MODULE_NAMES: Record<string, string> = {
  household: "Household",
  member: "Members",
  dashboard: "Dashboard",
  income: "Income",
  expense: "Expenses",
  catalog: "Categories and payment methods",
  bill: "Bills",
  loan: "Loans and EMI",
  budget: "Budgets",
  project: "Home projects",
  support: "Family support",
  recurring: "Recurring payments",
  report: "Reports",
  audit: "Activity log",
  subscription: "Plan",
  platform: "Support access",
};

/** Group the permission switches by module, in catalog order. */
export function groupPermissions(catalog: PermissionInfo[]) {
  const groups: { module: string; title: string; items: PermissionInfo[] }[] = [];
  for (const item of catalog) {
    let group = groups.find((g) => g.module === item.module);
    if (!group) {
      group = { module: item.module, title: MODULE_NAMES[item.module] ?? item.module, items: [] };
      groups.push(group);
    }
    group.items.push(item);
  }
  return groups;
}
