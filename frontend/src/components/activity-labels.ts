import type { AuditEntry } from "@/lib/api";

/** Plain-English wording for each kind of activity log entry. */
const LABELS: Record<string, string> = {
  "household.created": "created the household",
  "household.updated": "changed household details",
  "household.settings_updated": "changed reminder settings",
  "member.role_changed": "changed a member's role",
  "member.removed": "removed a member",
  "member.left": "left the household",
  "member.permissions_changed": "changed a member's permissions",
  "invitation.created": "sent an invitation",
  "invitation.resent": "resent an invitation",
  "invitation.revoked": "cancelled an invitation",
  "invitation.accepted": "accepted an invitation",
  "role.created": "created a role",
  "role.updated": "changed a role",
  "person.created": "added a family person",
  "person.updated": "edited a family person",
  "report.exported": "exported a report",
  "recurring.created": "set up a repeating payment",
  "recurring.updated": "changed a repeating payment",
  "recurring.paused": "paused a repeating payment",
  "recurring.resumed": "resumed a repeating payment",
  "recurring.ended": "ended a repeating payment",
  "recurring.confirmed": "confirmed a repeating payment",
  "recurring.skipped": "skipped a repeating payment",
  "expense.created": "added an expense",
  "expense.updated": "edited an expense",
  "expense.voided": "voided an expense",
  "income.created": "added income",
  "income.updated": "edited income",
  "income.voided": "voided income",
  "category.created": "added a category",
  "category.updated": "edited a category",
  "category.archived": "archived a category",
  "category.restored": "restored a category",
  "payment_method.created": "added a payment method",
  "payment_method.updated": "edited a payment method",
  "bill_account.created": "added a bill account",
  "bill_account.updated": "edited a bill account",
  "bill.created": "added a bill",
  "bill.updated": "edited a bill",
  "bill.amount_changed": "changed a bill amount",
  "bill.paid": "paid a bill",
  "bill.payment_voided": "voided a bill payment",
  "bill.cancelled": "cancelled a bill",
  "budget.created": "created a budget",
  "budget.updated": "edited a budget",
  "budget.deleted": "deleted a budget",
  "budget.copied": "copied a budget",
  "loan.created": "added a loan",
  "loan.updated": "edited a loan",
  "loan.emi_paid": "paid an EMI",
  "loan.prepaid": "prepaid a loan",
  "loan.rate_changed": "recorded a loan rate change",
  "loan.closed": "closed a loan",
  "loan.payment_voided": "undid a loan payment",
  "loan_principal.created": "recorded loan principal repaid",
  "loan_principal.voided": "voided loan principal repaid",
  "loan_received.created": "recorded loan money received",
  "account.created": "added a money account",
  "account.updated": "edited a money account",
  "account.archived": "archived a money account",
  "account.deleted": "deleted a money account",
  "account.transfer_created": "moved money between accounts",
  "account.transfer_voided": "undid a move between accounts",
  "subscription.upgrade_requested": "asked to upgrade the plan",
  "subscription.upgrade_cancelled": "cancelled a plan upgrade request",
  "subscription.upgrade_approved": "upgrade approved: the plan changed",
  "subscription.upgrade_declined": "plan upgrade request declined",
  "project.created": "started a home project",
  "project.updated": "edited a home project",
  "project.status_changed": "changed a project's status",
  "project.paid": "recorded a project payment",
  "project.payment_voided": "voided a project payment",
  "project.line_added": "added a project estimate line",
  "project.line_updated": "edited a project estimate line",
  "project.line_removed": "removed a project estimate line",
  "project.milestone_added": "added a project milestone",
  "project.milestone_updated": "edited a project milestone",
  "project.milestone_removed": "removed a project milestone",
  "contractor.created": "added a contractor",
  "contractor.updated": "edited a contractor",
  "contributor.created": "added a family member for support",
  "contributor.updated": "edited a family member for support",
  "transfer.created": "recorded a family money transfer",
  "transfer.updated": "edited a family money transfer",
  "transfer.received": "confirmed money received",
  "transfer.receipt_voided": "undid a money-received confirmation",
  "transfer.sent": "marked family money as sent",
  "transfer.cancelled": "cancelled a family money transfer",
  "support_in.created": "recorded money received from family",
  "support_in.voided": "voided money received from family",
  "support_out.created": "recorded money sent to family",
  "support_out.voided": "voided money sent to family",
  "support.requested": "(Family Finance support) asked to look at this household",
  "support.approved": "let Family Finance support look (read-only)",
  "support.declined": "declined a Family Finance support request",
  "support.revoked": "ended Family Finance support access",
  "support.viewed": "(Family Finance support) looked at a page",
  "household.suspended": "(Family Finance) suspended the household",
  "household.reactivated": "(Family Finance) reactivated the household",
  "subscription.changed": "(Family Finance) changed the plan",
  "plan.created": "created a plan",
  "plan.updated": "changed a plan",
  "admin.signed_in": "opened the Super Admin console",
  "admin.2fa_enabled": "switched on two-factor login",
  "admin.2fa_failed": "entered a wrong two-factor code",
  "user.suspended": "suspended a user",
  "user.reactivated": "reactivated a user",
  "user.login": "logged in",
  "user.registered": "signed up",
  "user.email_verified": "verified an email address",
  "user.password_changed": "changed a password",
  "user.password_reset": "reset a password",
  "user.login_failed": "failed to log in",
  "user.deletion_requested": "asked to delete their account",
  "user.deletion_cancelled": "cancelled deleting their account",
  "user.erased": "(system) erased a deleted account",
  "household.data_exported": "downloaded all household data",
  "household.deletion_requested": "asked to delete the household",
  "household.deletion_cancelled": "cancelled deleting the household",
};

const rupees = (value: unknown) =>
  new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 2 }).format(Number(value));

export function activityLabel(action: string) {
  return LABELS[action] ?? action;
}

export function activityDetail(entry: AuditEntry) {
  const c = entry.changes as Record<string, unknown>;
  if (entry.action.startsWith("invitation.") && typeof c.email === "string") return c.email;
  if (entry.action === "member.role_changed" && Array.isArray(c.role)) return `${c.role[0]} → ${c.role[1]}`;
  if (entry.action.startsWith("person.") && typeof c.name === "string") return c.name;
  if (/^(expense|income)\.(created|voided)$/.test(entry.action) && c.amount) {
    const what = typeof c.category === "string" ? `${c.category}, ` : "";
    const why = typeof c.reason === "string" && c.reason ? ` (${c.reason})` : "";
    return `${what}${rupees(c.amount)}${why}`;
  }
  if (/^(category|payment_method)\./.test(entry.action)) {
    const name = c.name ?? c.label;
    if (typeof name === "string") return name;
  }
  if (/^(project|contractor)\./.test(entry.action)) {
    const name = c.project ?? c.name;
    const amount = c.amount ? `, ${rupees(c.amount)}` : "";
    if (typeof name === "string") return `${name}${amount}`;
  }
  if (entry.action.startsWith("transfer.") && typeof c.from === "string") {
    return `${c.from} → ${c.to}${c.amount ? `, ${rupees(c.received ?? c.amount)}` : ""}`;
  }
  if (entry.action.startsWith("contributor.") && typeof c.name === "string") return c.name;
  if (/^support_(in|out)\.(created|voided)$/.test(entry.action) && c.amount) return rupees(c.amount);
  if (entry.action === "support.viewed" && typeof c.path === "string") {
    return c.path.replace(/^\/api\/v1\/households\/[^/]+\/?/, "") || "overview";
  }
  if (entry.action === "support.approved" && c.hours) return `for ${c.hours} hours`;
  if (entry.action === "subscription.changed" && Array.isArray(c.plan)) return `${c.plan[0]} → ${c.plan[1]}`;
  if (/^(support\.requested|household\.(suspended|reactivated))$/.test(entry.action) && typeof c.reason === "string") {
    return c.reason;
  }
  const fields = Object.keys(c).filter((k) => Array.isArray(c[k]));
  return fields.length ? fields.join(", ").replaceAll("_", " ") : "";
}
