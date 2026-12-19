/**
 * The one place the frontend talks to the Django API.
 *
 * - The access token lives only in this module's memory (never localStorage),
 *   so a malicious script cannot read it from storage.
 * - The refresh token is an HttpOnly cookie the browser sends automatically to
 *   /api/v1/auth/refresh. When an access token expires (401), we refresh once
 *   and retry the request.
 */

export type ApiErrorBody = {
  error: {
    code: string;
    message: string;
    fields?: Record<string, string[] | Record<string, string[]>>;
  };
};

function waitText(body: Partial<ApiErrorBody> | null) {
  const seconds = Number(body?.error?.message?.match(/(\d+) seconds?/)?.[1] ?? 60);
  return seconds >= 90 ? `about ${Math.ceil(seconds / 60)} minutes` : `${seconds} seconds`;
}

export class ApiError extends Error {
  status: number;
  code: string;
  fields: Record<string, string[]>;

  constructor(status: number, body: Partial<ApiErrorBody> | null) {
    super(
      status === 429
        ? `Too many attempts. Please wait ${waitText(body)} and try again.`
        : (body?.error?.message ?? "Something went wrong. Please try again."),
    );
    this.status = status;
    this.code = body?.error?.code ?? "unknown_error";
    this.fields = (body?.error?.fields as Record<string, string[]>) ?? {};
  }
}

export type User = {
  id: string;
  email: string;
  full_name: string;
  phone: string;
  is_email_verified: boolean;
  date_joined: string;
  /** Family Finance staff: may open the Super Admin console (after two-factor login). */
  is_platform_admin?: boolean;
};

export type Household = {
  id: string;
  name: string;
  currency: string;
  timezone: string;
  fy_start_month: number;
  personal_visibility: "CREATOR_AND_ADMINS" | "ALL_MEMBERS";
  status: "ACTIVE" | "SUSPENDED" | "DELETION_PENDING";
  created_at: string;
  my_role: { code: string; name: string } | null;
  my_permissions: string[];
  my_member_id: string | null;
  /** Set when a Super Admin is looking in read-only support mode: when that access ends. */
  support_until?: string | null;
  /** Set while a deletion is pending: the day everything is erased. */
  deletion_scheduled_for?: string | null;
};

export type RoleBrief = { id: string; code: string; name: string };

export type Member = {
  id: string;
  user_id: string;
  full_name: string;
  email: string;
  role: RoleBrief;
  status: "ACTIVE" | "REMOVED";
  joined_at: string;
};

export type MemberDetail = Member & {
  overrides: Record<string, boolean>;
  role_permissions: string[];
  effective_permissions: string[];
};

export type Role = RoleBrief & {
  is_system: boolean;
  editable: boolean;
  permissions: string[];
  member_count: number;
};

export type PermissionInfo = { code: string; module: string; description: string };

export type Invitation = {
  id: string;
  email: string;
  role: RoleBrief;
  status: "PENDING" | "ACCEPTED" | "REVOKED" | "EXPIRED";
  invited_by_name: string;
  expires_at: string;
  created_at: string;
};

export type InvitationList = { results: Invitation[]; places_used: number; member_limit: number };

export type InvitationPreview = {
  household_name: string;
  invited_by_name: string;
  role_name: string;
  email: string;
  expires_at: string;
  status: Invitation["status"];
};

export type FamilyPerson = {
  id: string;
  name: string;
  relationship: string;
  city: string;
  phone: string;
  member_id: string | null;
  member_name?: string;
  is_active: boolean;
};

export type HouseholdSettings = {
  budget_thresholds: number[];
  reminder_days_before: number;
  email_amounts_enabled: boolean;
};

export type AuditEntry = {
  id: number;
  action: string;
  actor_user_id: string | null;
  actor_name: string | null;
  actor_type: string;
  entity_type: string;
  entity_id: string;
  changes: Record<string, unknown>;
  created_at: string;
};

export type Page<T> = { count: number; next: string | null; previous: string | null; results: T[] };

// ---- Money (Phase 7) -----------------------------------------------------

export type Kind = "EXPENSE" | "INCOME";
export type Nature = "REGULAR" | "EXTRA";

export type Category = {
  id: string;
  parent_id: string | null;
  kind: Kind;
  name: string;
  default_nature: Nature;
  icon: string;
  colour: string;
  sort_order: number;
  is_system: boolean;
  is_archived: boolean;
};

export type PaymentMethodType =
  | "CASH"
  | "UPI"
  | "DEBIT_CARD"
  | "CREDIT_CARD"
  | "NET_BANKING"
  | "NEFT"
  | "IMPS"
  | "RTGS"
  | "CHEQUE"
  | "WALLET"
  | "OTHER";

export type PaymentMethod = {
  id: string;
  type: PaymentMethodType;
  label: string;
  is_active: boolean;
  sort_order: number;
};

type Ref = { id: string; name: string };

export type Txn = {
  id: string;
  txn_date: string;
  flow_class: "INCOME" | "EXPENSE" | string;
  direction: 1 | -1;
  amount: string;
  category: (Ref & { colour: string; icon: string }) | null;
  subcategory: Ref | null;
  payment_method: (Ref & { type: PaymentMethodType }) | null;
  account: (Ref & { kind: MoneyAccountKind }) | null;
  paid_by_person: Ref | null;
  description: string;
  nature: Nature | "";
  scope: "FAMILY" | "PERSONAL";
  entry_mode: "QUICK" | "DETAILED" | "SYSTEM";
  source_type: string;
  reference_no: string;
  is_void: boolean;
  voided_at: string | null;
  void_reason: string;
  version: number;
  created_by_name: string | null;
  created_at: string;
  can_edit: boolean;
};

export type TxnPage = Page<Txn> & { total_amount?: string };

export type TxnInput = {
  txn_date: string;
  amount: string;
  category_id: string;
  subcategory_id?: string | null;
  payment_method_id?: string | null;
  account_id?: string | null;
  paid_by_person_id?: string | null;
  description?: string;
  nature?: Nature | "";
  scope?: "FAMILY" | "PERSONAL";
  entry_mode?: "QUICK" | "DETAILED";
  reference_no?: string;
  version?: number;
};

export type TxnFilters = {
  account?: string;
  from?: string;
  to?: string;
  category?: string;
  payment_method?: string;
  person?: string;
  scope?: string;
  nature?: string;
  q?: string;
  flow?: string;
  include_void?: boolean;
  page?: number;
  page_size?: number;
};

export type DashboardSummary = {
  from: string;
  to: string;
  can_see_income: boolean;
  can_see_expenses: boolean;
  income: string;
  expense: string;
  net_savings: string;
  regular: string;
  extra: string;
  debt_reduced: string;
  support_in: string;
  support_out: string;
  income_count: number;
  expense_count: number;
  previous: { from: string; to: string; income: string; expense: string; net_savings: string };
  some_personal_hidden: boolean;
};

export type BreakdownRow = {
  category_id: string;
  name: string;
  colour: string;
  icon: string;
  amount: string;
  count: number;
};

export type TrendRow = { month: string; income: string; expense: string };

// ---- Bills, budgets, notifications (Phase 8) -------------------------------

export type BillAccount = {
  id: string;
  provider_name: string;
  category_id: string;
  subcategory_id: string | null;
  category: { id: string; name: string; icon: string; colour: string };
  consumer_number_masked: string;
  usual_amount: string | null;
  due_day: number;
  reminder_days: number;
  payment_method_id: string | null;
  start_month: string;
  is_active: boolean;
  notes: string;
};

export type BillAccountInput = Partial<Omit<BillAccount, "id" | "category" | "consumer_number_masked">> & {
  consumer_number?: string;
};

export type BillStatus = "UNPAID" | "PARTIALLY_PAID" | "PAID" | "CANCELLED";

export type BillPayment = {
  id: string;
  payment_date: string;
  amount: string;
  payment_method: string | null;
  reference_no: string;
  is_void: boolean;
  paid_by: string | null;
  created_at: string;
};

export type Bill = {
  id: string;
  account: {
    id: string;
    provider_name: string;
    category: string;
    icon: string;
    colour: string;
    consumer_number_masked: string;
    payment_method_id: string | null;
  };
  billing_month: string;
  amount: string;
  due_date: string;
  status: BillStatus;
  display_status: BillStatus | "OVERDUE";
  amount_paid: string;
  remaining: string;
  is_estimate: boolean;
  notes: string;
  version: number;
  payments: BillPayment[];
};

export type BillSummary = {
  month: string;
  total: string;
  paid: string;
  count: number;
  paid_count: number;
  due_count: number;
  overdue_count: number;
  next_due: Bill | null;
};

export type BudgetLine = { id?: string; category_id: string; amount: string };

export type Budget = {
  id: string;
  period_type: "MONTH" | "YEAR";
  period_start: string;
  period_end: string;
  year_basis: "FY" | "CALENDAR" | "";
  overall_amount: string | null;
  name: string;
  label: string;
  lines: BudgetLine[];
};

export type BudgetStatus = "OK" | "WARNING" | "OVER";
type Figures = { amount: string; actual: string; remaining: string; percent: number; status: BudgetStatus };

export type BudgetProgress = {
  from: string;
  to: string;
  overall: Figures & { is_sum_of_lines: boolean };
  total_expenses: string;
  lines: (Figures & {
    id: string;
    category: { id: string; name: string; parent_id: string | null; icon: string; colour: string };
  })[];
};

export type BudgetCompareRow = {
  period_start: string;
  label: string;
  budget: string;
  actual: string;
  percent: number;
  status: BudgetStatus;
};

// ---- Loans & EMI (Phase 9) --------------------------------------------------

export type LoanType = "HOME" | "CAR" | "BIKE" | "PERSONAL" | "EDUCATION" | "CONSUMER" | "GOLD" | "OTHER";
export type LoanStatus = "ACTIVE" | "CLOSED" | "FORECLOSED";

export type LoanInstallment = {
  id: string;
  installment_no: number;
  schedule_version: number;
  due_date: string;
  opening_balance: string;
  emi_amount: string;
  principal_component: string;
  interest_component: string;
  closing_balance: string;
  status: "SCHEDULED" | "PARTIALLY_PAID" | "PAID" | "SUPERSEDED";
  paid: string;
};

export type LoanPayment = {
  id: string;
  payment_date: string;
  payment_type: "EMI" | "PREPAYMENT" | "FORECLOSURE" | "CHARGES";
  installment_no: number | null;
  amount: string;
  principal_amount: string;
  interest_amount: string;
  charges_amount: string;
  prepayment_option: "REDUCE_TENURE" | "REDUCE_EMI" | "";
  split_source: "SCHEDULE" | "USER_OVERRIDE";
  payment_method: string | null;
  reference_no: string;
  is_void: boolean;
  created_by_name: string | null;
};

export type Loan = {
  id: string;
  label: string;
  loan_type: LoanType;
  loan_type_label: string;
  lender_name: string;
  account_last4: string;
  borrower_person_id: string | null;
  borrower_name: string | null;
  principal_amount: string;
  is_running: boolean;
  opening_outstanding: string;
  opening_date: string;
  annual_rate: string;
  interest_method: "REDUCING" | "FLAT";
  tenure_months: number;
  emi_amount: string;
  first_emi_date: string;
  emi_day: number;
  disbursement_date: string | null;
  record_disbursement: boolean;
  payment_method_id: string | null;
  status: LoanStatus;
  closed_on: string | null;
  notes: string;
  version: number;
  figures: {
    outstanding: string;
    principal_paid: string;
    interest_paid: string;
    charges_paid: string;
    paid_count: number;
    remaining_count: number;
    remaining_interest: string;
    next_installment: LoanInstallment | null;
    closure_date: string | null;
    percent_repaid: number;
  };
  payments?: LoanPayment[];
  rate_changes?: { id: string; effective_date: string; old_rate: string; new_rate: string; keep: "EMI" | "TENURE" }[];
};

export type LoanInput = {
  loan_type: LoanType;
  lender_name: string;
  account_last4?: string;
  borrower_person_id?: string | null;
  payment_method_id?: string | null;
  principal_amount: string;
  is_running: boolean;
  opening_outstanding?: string;
  annual_rate: string;
  interest_method: "REDUCING" | "FLAT";
  tenure_months: number;
  emi_amount?: string | null;
  first_emi_date: string;
  disbursement_date?: string | null;
  record_disbursement?: boolean;
  notes?: string;
};

type ScheduleRow = Omit<LoanInstallment, "id" | "schedule_version" | "status" | "paid">;

export type LoanPreview = {
  suggested_emi: string;
  emi_amount: string;
  months: number;
  total_interest: string;
  total_payable: string;
  closure_date: string;
  effective_rate: string | null;
  rows: ScheduleRow[];
};

export type ScheduleChange = {
  old_emi: string;
  new_emi: string;
  old_months: number;
  new_months: number;
  old_closure_date: string;
  new_closure_date: string | null;
  interest_saved?: string;
  interest_change?: string;
  new_outstanding?: string;
};

export type ClosePreview = { principal: string; interest: string; charges: string; total: string; interest_saved: string };

export type LoanPayInput = {
  installment_id?: string;
  payment_date: string;
  amount?: string;
  principal_amount?: string;
  interest_amount?: string;
  charges_amount?: string;
  payment_method_id?: string | null;
  reference_no?: string;
};

export type LoanSummary = {
  active_count: number;
  closed_count: number;
  outstanding: string;
  emi_this_month: string;
  paid_this_month: string;
  due_this_month_count: number;
  overdue_count: number;
  principal_paid_fy: string;
  interest_paid_fy: string;
  fy_start: string;
  next_due: {
    loan_id: string;
    loan: string;
    installment_id: string;
    installment_no: number;
    due_date: string;
    amount: string;
  } | null;
};

export type AppNotification = {
  id: string;
  type: string;
  title: string;
  body: string;
  link: string;
  read_at: string | null;
  created_at: string;
};

function query(params: Record<string, string | number | boolean | undefined>) {
  const qs = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "" && value !== false) qs.set(key, String(value));
  }
  const text = qs.toString();
  return text ? `?${text}` : "";
}

type SessionResponse = { access: string; user: User };

const BASE = "/api/v1";
let accessToken: string | null = null;
let refreshing: Promise<SessionResponse | null> | null = null;

export function setAccessToken(token: string | null) {
  accessToken = token;
}

// ---- Home projects (Phase 10) ----------------------------------------------

export type ProjectType = "FURNITURE" | "PAINTING" | "PLUMBING" | "CONSTRUCTION" | "WATERPROOFING" | "RENOVATION" | "ELECTRICAL" | "OTHER";
export type ProjectStatus = "PLANNED" | "IN_PROGRESS" | "ON_HOLD" | "COMPLETED" | "CANCELLED";
export type CostLineType = "MATERIAL" | "LABOUR" | "OTHER";

export type Contractor = { id: string; name: string; trade: string; phone: string; notes: string; is_active: boolean };

export type CostLine = {
  id: string;
  line_type: CostLineType;
  description: string;
  quantity: string | null;
  unit: string;
  unit_cost: string | null;
  estimated_amount: string;
  sort_order: number;
};
export type CostLineInput = Partial<Omit<CostLine, "id">>;

export type Milestone = { id: string; name: string; due_date: string | null; planned_amount: string; sort_order: number };
export type MilestoneInput = Partial<Omit<Milestone, "id">>;

export type ProjectSummary = {
  estimate: string;
  cost_lines_total: string;
  actual: string;
  remaining: string;
  percent: number | null;
  over_budget: boolean;
  payment_count: number;
  unassigned: string;
  milestones_planned: string;
  cost_lines: (CostLine & { actual: string })[];
  milestones: (Milestone & { paid: string; status: "PAID" | "PARTIALLY_PAID" | "PENDING" })[];
};

export type ProjectPayment = {
  id: string;
  txn_date: string;
  amount: string;
  description: string;
  cost_line_id: string | null;
  milestone_id: string | null;
  payment_method: string | null;
  paid_by: string | null;
  reference_no: string;
  is_void: boolean;
  created_by_name: string | null;
};

export type Project = {
  id: string;
  name: string;
  project_type: ProjectType;
  project_type_label: string;
  contractor_id: string | null;
  contractor_name: string | null;
  category_id: string;
  subcategory_id: string | null;
  category: string;
  estimated_budget: string | null;
  start_date: string | null;
  end_date: string | null;
  status: ProjectStatus;
  status_label: string;
  notes: string;
  version: number;
  figures: { estimate: string; actual: string; remaining: string; percent: number | null; over_budget: boolean; payment_count: number };
  summary?: ProjectSummary;
  payments?: ProjectPayment[];
};

export type ProjectInput = {
  name?: string;
  project_type?: ProjectType;
  contractor_id?: string | null;
  category_id?: string;
  subcategory_id?: string | null;
  estimated_budget?: string | null;
  start_date?: string | null;
  end_date?: string | null;
  status?: ProjectStatus;
  notes?: string;
  version?: number;
  cost_lines?: CostLineInput[];
  milestones?: MilestoneInput[];
};

export type ProjectPaymentInput = {
  txn_date: string;
  amount: string;
  cost_line_id?: string | null;
  milestone_id?: string | null;
  payment_method_id?: string | null;
  paid_by_person_id?: string | null;
  description?: string;
  reference_no?: string;
};

// ---- Family support (Phase 10) ---------------------------------------------

export type Relationship = "FATHER" | "MOTHER" | "SPOUSE" | "SON" | "DAUGHTER" | "BROTHER" | "SISTER" | "OTHER";
export type Contributor = {
  id: string;
  label: string;
  name: string;
  relationship: Relationship;
  relationship_label: string;
  relationship_note: string;
  city: string;
  party_role: "SENDER" | "RECEIVER" | "BOTH";
  family_person_id: string | null;
  family_person_name: string | null;
  phone: string;
  is_active: boolean;
};

export type TransferDirection = "INBOUND" | "OUTBOUND" | "INTERNAL";
export type TransferMethod = "UPI" | "NEFT" | "IMPS" | "BANK_TRANSFER" | "CASH";
export type TransferPurpose = "HOUSEHOLD_EXPENSES" | "RATION" | "BILLS" | "MEDICAL" | "EDUCATION" | "FAMILY_SUPPORT" | "OTHER";
export type TransferStatus = "PENDING" | "SENT" | "PARTIALLY_RECEIVED" | "RECEIVED" | "CANCELLED";
export type PersonRef = { id: string; name: string; city: string; relationship: string };

export type TransferReceipt = {
  id: string;
  received_date: string;
  amount: string;
  received_by: string | null;
  note: string;
  is_void: boolean;
  created_by_name: string | null;
};

export type Transfer = {
  id: string;
  direction: TransferDirection;
  direction_label: string;
  sender: PersonRef;
  receiver: PersonRef;
  amount: string;
  transfer_date: string;
  applicable_month: string;
  method: TransferMethod;
  method_label: string;
  reference_id: string;
  purpose: TransferPurpose;
  purpose_label: string;
  purpose_note: string;
  status: TransferStatus;
  status_label: string;
  amount_received: string;
  pending: string;
  note: string;
  version: number;
  receipts: TransferReceipt[];
  created_by_name: string | null;
  created_at: string;
};

export type TransferInput = {
  direction: TransferDirection;
  sender_id: string;
  receiver_id: string;
  amount: string;
  transfer_date: string;
  applicable_month?: string;
  method: TransferMethod;
  reference_id?: string;
  purpose?: TransferPurpose;
  purpose_note?: string;
  note?: string;
  status?: "PENDING" | "SENT";
  received_on?: string | null;
};

export type TransferFilters = {
  direction?: string;
  status?: string;
  person?: string;
  month?: string;
  from?: string;
  to?: string;
};

export type SupportPersonTotal = { id: string; name: string; relationship: string; city: string; amount: string };
export type SupportSummary = {
  from: string;
  to: string;
  received: string;
  sent: string;
  net: string;
  internal: string;
  pending_inbound: string;
  pending_count: number;
  planned_outbound: string;
  months: { month: string; received: string; sent: string; internal: string }[];
  by_sender: SupportPersonTotal[];
  by_receiver: SupportPersonTotal[];
  internal_by_receiver: SupportPersonTotal[];
};

async function parse<T>(response: Response): Promise<T> {
  if (response.status === 204) return undefined as T;
  const body = await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(response.status, body);
  return body as T;
}

/** Swap the refresh cookie for a new access token. Returns null if logged out. */
export function refreshSession(): Promise<SessionResponse | null> {
  // Several requests may fail at once; share one refresh call between them.
  refreshing ??= fetch(`${BASE}/auth/refresh`, { method: "POST", credentials: "same-origin" })
    .then(async (response) => {
      if (!response.ok) {
        setAccessToken(null);
        return null;
      }
      const session = (await response.json()) as SessionResponse;
      setAccessToken(session.access);
      return session;
    })
    .finally(() => {
      refreshing = null;
    });
  return refreshing;
}

export async function api<T>(
  path: string,
  options: { method?: string; body?: unknown; retry?: boolean; headers?: Record<string, string> } = {},
): Promise<T> {
  const { method = "GET", body, retry = true } = options;
  const headers: Record<string, string> = { Accept: "application/json", ...options.headers };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;

  const response = await fetch(`${BASE}${path}`, {
    method,
    headers,
    credentials: "same-origin",
    body: body === undefined ? undefined : JSON.stringify(body),
  });

  if (response.status === 401 && retry && accessToken) {
    const session = await refreshSession();
    if (session) return api<T>(path, { ...options, retry: false });
  }
  return parse<T>(response);
}

// ---- Endpoints -----------------------------------------------------------

export const authApi = {
  register: (data: { email: string; full_name: string; password: string; accept_privacy: boolean }) =>
    api<User>("/auth/register", { method: "POST", body: data }),
  verifyEmail: (token: string) => api<User>("/auth/verify-email", { method: "POST", body: { token } }),
  resendVerification: (email: string) =>
    api<{ detail: string }>("/auth/resend-verification", { method: "POST", body: { email } }),
  login: async (data: { email: string; password: string }) => {
    const session = await api<SessionResponse>("/auth/login", { method: "POST", body: data });
    setAccessToken(session.access);
    return session;
  },
  logout: async () => {
    await api<void>("/auth/logout", { method: "POST", retry: false });
    setAccessToken(null);
  },
  me: () => api<User>("/me"),
  updateMe: (data: { full_name?: string; phone?: string }) => api<User>("/me", { method: "PATCH", body: data }),
  /** Logs out every other device and returns a fresh session for this one. */
  changePassword: async (data: { current_password: string; new_password: string }) => {
    const session = await api<SessionResponse>("/me/change-password", { method: "POST", body: data });
    setAccessToken(session.access);
    return session;
  },
};

const h = (id: string) => `/households/${id}`;

export const householdApi = {
  mine: () => api<Household[]>("/me/households"),
  create: (data: { name: string; timezone: string; fy_start_month: number }) =>
    api<Household>("/households", { method: "POST", body: data }),
  get: (id: string) => api<Household>(h(id)),
  update: (id: string, data: Partial<Pick<Household, "name" | "fy_start_month" | "personal_visibility">>) =>
    api<Household>(h(id), { method: "PATCH", body: data }),
  settings: (id: string) => api<HouseholdSettings>(`${h(id)}/settings`),
  updateSettings: (id: string, data: Partial<HouseholdSettings>) =>
    api<HouseholdSettings>(`${h(id)}/settings`, { method: "PATCH", body: data }),
  leave: (id: string) => api<void>(`${h(id)}/leave`, { method: "POST" }),

  members: (id: string, status: "ACTIVE" | "all" = "ACTIVE") =>
    api<Page<Member>>(`${h(id)}/members?status=${status}&page_size=100`),
  member: (id: string, memberId: string) => api<MemberDetail>(`${h(id)}/members/${memberId}`),
  changeRole: (id: string, memberId: string, roleId: string) =>
    api<MemberDetail>(`${h(id)}/members/${memberId}`, { method: "PATCH", body: { role_id: roleId } }),
  removeMember: (id: string, memberId: string) =>
    api<void>(`${h(id)}/members/${memberId}`, { method: "DELETE" }),
  setOverrides: (id: string, memberId: string, overrides: Record<string, boolean>) =>
    api<MemberDetail>(`${h(id)}/members/${memberId}/permissions`, {
      method: "PUT",
      body: { overrides },
    }),

  roles: (id: string) => api<Role[]>(`${h(id)}/roles`),
  createRole: (id: string, data: { name: string; permissions: string[] }) =>
    api<Role>(`${h(id)}/roles`, { method: "POST", body: data }),
  updateRole: (id: string, roleId: string, data: { name?: string; permissions?: string[] }) =>
    api<Role>(`${h(id)}/roles/${roleId}`, { method: "PATCH", body: data }),
  permissionCatalog: () => api<PermissionInfo[]>("/permissions"),

  invitations: (id: string) => api<InvitationList>(`${h(id)}/invitations`),
  invite: (id: string, data: { email: string; role_id: string }) =>
    api<Invitation>(`${h(id)}/invitations`, { method: "POST", body: data }),
  resendInvitation: (id: string, invitationId: string) =>
    api<Invitation>(`${h(id)}/invitations/${invitationId}/resend`, { method: "POST" }),
  revokeInvitation: (id: string, invitationId: string) =>
    api<void>(`${h(id)}/invitations/${invitationId}`, { method: "DELETE" }),

  people: (id: string) => api<FamilyPerson[]>(`${h(id)}/people`),
  addPerson: (id: string, data: Partial<FamilyPerson>) =>
    api<FamilyPerson>(`${h(id)}/people`, { method: "POST", body: data }),
  updatePerson: (id: string, personId: string, data: Partial<FamilyPerson>) =>
    api<FamilyPerson>(`${h(id)}/people/${personId}`, { method: "PATCH", body: data }),

  auditLogs: (id: string, page = 1) => api<Page<AuditEntry>>(`${h(id)}/audit-logs?page=${page}`),
};

export type LedgerKind = "income" | "expenses";

export const moneyApi = {
  categories: (id: string, params: { kind?: Kind; include_archived?: boolean } = {}) =>
    api<Category[]>(`${h(id)}/categories${query(params)}`),
  addCategory: (id: string, data: Partial<Category>) =>
    api<Category>(`${h(id)}/categories`, { method: "POST", body: data }),
  updateCategory: (id: string, categoryId: string, data: Partial<Category>) =>
    api<Category>(`${h(id)}/categories/${categoryId}`, { method: "PATCH", body: data }),
  archiveCategory: (id: string, categoryId: string, archived: boolean) =>
    api<Category>(`${h(id)}/categories/${categoryId}/${archived ? "archive" : "restore"}`, { method: "POST" }),

  paymentMethods: (id: string, includeInactive = false) =>
    api<PaymentMethod[]>(`${h(id)}/payment-methods${query({ include_inactive: includeInactive })}`),
  addPaymentMethod: (id: string, data: Partial<PaymentMethod>) =>
    api<PaymentMethod>(`${h(id)}/payment-methods`, { method: "POST", body: data }),
  updatePaymentMethod: (id: string, methodId: string, data: Partial<PaymentMethod>) =>
    api<PaymentMethod>(`${h(id)}/payment-methods/${methodId}`, { method: "PATCH", body: data }),

  list: (id: string, kind: LedgerKind | "transactions", filters: TxnFilters = {}) =>
    api<TxnPage>(`${h(id)}/${kind}${query(filters)}`),
  create: (id: string, kind: LedgerKind, data: TxnInput, idempotencyKey: string) =>
    api<Txn>(`${h(id)}/${kind}`, { method: "POST", body: data, headers: { "Idempotency-Key": idempotencyKey } }),
  update: (id: string, kind: LedgerKind, txnId: string, data: Partial<TxnInput>) =>
    api<Txn>(`${h(id)}/${kind}/${txnId}`, { method: "PATCH", body: data }),
  void: (id: string, kind: LedgerKind, txnId: string, reason: string) =>
    api<Txn>(`${h(id)}/${kind}/${txnId}/void`, { method: "POST", body: { reason } }),
  checkDuplicate: (id: string, data: { amount: string; category_id: string; txn_date: string; reference_no?: string }) =>
    api<{ duplicates: Txn[] }>(`${h(id)}/expenses/check-duplicate`, { method: "POST", body: data }),

  summary: (id: string, from?: string, to?: string) =>
    api<DashboardSummary>(`${h(id)}/dashboard/summary${query({ from, to })}`),
  breakdown: (id: string, from?: string, to?: string, flow: Kind = "EXPENSE") =>
    api<BreakdownRow[]>(`${h(id)}/dashboard/category-breakdown${query({ from, to, flow })}`),
  trend: (id: string, months = 6) => api<TrendRow[]>(`${h(id)}/dashboard/trend${query({ months })}`),
};

export const billApi = {
  accounts: (id: string) => api<BillAccount[]>(`${h(id)}/bill-accounts`),
  addAccount: (id: string, data: BillAccountInput) =>
    api<BillAccount>(`${h(id)}/bill-accounts`, { method: "POST", body: data }),
  updateAccount: (id: string, accountId: string, data: BillAccountInput) =>
    api<BillAccount>(`${h(id)}/bill-accounts/${accountId}`, { method: "PATCH", body: data }),
  list: (id: string, month: string, status = "all") => api<Bill[]>(`${h(id)}/bills${query({ month, status })}`),
  add: (id: string, data: { account_id: string; billing_month: string; amount: string; due_date?: string }) =>
    api<Bill>(`${h(id)}/bills`, { method: "POST", body: data }),
  update: (id: string, billId: string, data: { amount?: string; due_date?: string; notes?: string; version?: number }) =>
    api<Bill>(`${h(id)}/bills/${billId}`, { method: "PATCH", body: data }),
  pay: (
    id: string,
    billId: string,
    data: {
      payment_date: string;
      amount: string;
      payment_method_id?: string | null;
      reference_no?: string;
      includes_late_fee?: boolean;
    },
  ) => api<Bill>(`${h(id)}/bills/${billId}/payments`, { method: "POST", body: data }),
  voidPayment: (id: string, billId: string, paymentId: string) =>
    api<Bill>(`${h(id)}/bills/${billId}/payments/${paymentId}/void`, { method: "POST" }),
  cancel: (id: string, billId: string) => api<Bill>(`${h(id)}/bills/${billId}/cancel`, { method: "POST" }),
  summary: (id: string) => api<BillSummary>(`${h(id)}/bills/summary`),
};

export const budgetApi = {
  current: (id: string, periodType: "MONTH" | "YEAR", date?: string) =>
    api<{ budget: Budget | null; progress: BudgetProgress | null }>(
      `${h(id)}/budgets/current${query({ period_type: periodType, date })}`,
    ),
  list: (id: string, periodType?: "MONTH" | "YEAR") =>
    api<Page<Budget>>(`${h(id)}/budgets${query({ period_type: periodType, page_size: 100 })}`),
  create: (id: string, data: Partial<Budget>) => api<Budget>(`${h(id)}/budgets`, { method: "POST", body: data }),
  update: (id: string, budgetId: string, data: Partial<Budget>) =>
    api<Budget>(`${h(id)}/budgets/${budgetId}`, { method: "PATCH", body: data }),
  remove: (id: string, budgetId: string) => api<void>(`${h(id)}/budgets/${budgetId}`, { method: "DELETE" }),
  copy: (id: string, budgetId: string, periodStart: string) =>
    api<Budget>(`${h(id)}/budgets/${budgetId}/copy`, { method: "POST", body: { period_start: periodStart } }),
  compare: (id: string, months = 6) => api<BudgetCompareRow[]>(`${h(id)}/budgets/compare${query({ months })}`),
};

export const loanApi = {
  list: (id: string) => api<Loan[]>(`${h(id)}/loans`),
  get: (id: string, loanId: string) => api<Loan>(`${h(id)}/loans/${loanId}`),
  create: (id: string, data: LoanInput) => api<Loan>(`${h(id)}/loans`, { method: "POST", body: data }),
  update: (id: string, loanId: string, data: Partial<Pick<Loan, "lender_name" | "account_last4" | "borrower_person_id" | "payment_method_id" | "notes" | "loan_type" | "version">>) =>
    api<Loan>(`${h(id)}/loans/${loanId}`, { method: "PATCH", body: data }),
  preview: (id: string, data: Partial<LoanInput>) =>
    api<LoanPreview>(`${h(id)}/loans/schedule-preview`, { method: "POST", body: data }),
  schedule: (id: string, loanId: string, all = false) =>
    api<LoanInstallment[]>(`${h(id)}/loans/${loanId}/schedule${query({ all: all || undefined })}`),
  pay: (id: string, loanId: string, data: LoanPayInput) =>
    api<Loan>(`${h(id)}/loans/${loanId}/payments`, { method: "POST", body: data }),
  voidPayment: (id: string, loanId: string, paymentId: string) =>
    api<Loan>(`${h(id)}/loans/${loanId}/payments/${paymentId}/void`, { method: "POST" }),
  prepay: (id: string, loanId: string, data: LoanPayInput & { amount: string; prepayment_option: string; preview?: boolean }) =>
    api<{ preview: ScheduleChange; loan?: Loan }>(`${h(id)}/loans/${loanId}/prepayments`, { method: "POST", body: data }),
  changeRate: (id: string, loanId: string, data: { effective_date: string; new_rate: string; keep: "EMI" | "TENURE"; preview?: boolean }) =>
    api<{ preview: ScheduleChange; loan?: Loan }>(`${h(id)}/loans/${loanId}/rate-changes`, { method: "POST", body: data }),
  close: (id: string, loanId: string, data: LoanPayInput & { preview?: boolean }) =>
    api<{ preview: ClosePreview; loan?: Loan }>(`${h(id)}/loans/${loanId}/close`, { method: "POST", body: data }),
  summary: (id: string) => api<LoanSummary>(`${h(id)}/loans/summary`),
};

// ---- Money accounts -------------------------------------------------------

export type MoneyAccountKind = "BANK" | "CASH" | "WALLET" | "CREDIT_CARD" | "OTHER";

export type MoneyAccount = {
  id: string;
  name: string;
  kind: MoneyAccountKind;
  kind_label: string;
  institution: string;
  last4: string;
  masked_number: string;
  holder_id: string | null;
  holder_name: string | null;
  opening_balance: string;
  opening_date: string;
  credit_limit: string | null;
  include_in_total: boolean;
  is_archived: boolean;
  notes: string;
  version: number;
  balance: string | null;
  due: string | null;
  available_credit: string | null;
  created_at: string;
};

export type MoneyAccountInput = Partial<
  Pick<
    MoneyAccount,
    | "name"
    | "kind"
    | "institution"
    | "last4"
    | "holder_id"
    | "opening_balance"
    | "opening_date"
    | "credit_limit"
    | "include_in_total"
    | "is_archived"
    | "notes"
    | "version"
  >
>;

export type AccountsSummary = {
  as_of: string;
  money_you_have: string;
  card_dues: string;
  net: string;
  by_kind: { kind: MoneyAccountKind; label: string; balance: string }[];
  accounts: number;
};

export type StatementItem = {
  kind: "entry" | "transfer";
  id: string;
  date: string;
  description: string;
  flow_class: string;
  category: string | null;
  amount: string;
  balance_after: string;
  source_type: string;
};

export type AccountStatement = {
  from: string;
  to: string;
  opening: string;
  money_in: string;
  money_out: string;
  closing: string;
  items: StatementItem[];
  account: MoneyAccount;
};

export type AccountTransfer = {
  id: string;
  from_account_id: string;
  from_account_name: string;
  to_account_id: string;
  to_account_name: string;
  amount: string;
  transfer_date: string;
  note: string;
  reference_no: string;
  is_void: boolean;
  created_by_name: string | null;
  created_at: string;
};

export type AccountTransferInput = {
  from_account_id: string;
  to_account_id: string;
  amount: string;
  transfer_date: string;
  note?: string;
  reference_no?: string;
};

export const accountApi = {
  list: (id: string, includeArchived = false) =>
    api<MoneyAccount[]>(`${h(id)}/accounts${query({ include_archived: includeArchived || undefined })}`),
  summary: (id: string) => api<AccountsSummary>(`${h(id)}/accounts/summary`),
  get: (id: string, accountId: string) => api<MoneyAccount>(`${h(id)}/accounts/${accountId}`),
  create: (id: string, data: MoneyAccountInput) => api<MoneyAccount>(`${h(id)}/accounts`, { method: "POST", body: data }),
  update: (id: string, accountId: string, data: MoneyAccountInput) =>
    api<MoneyAccount>(`${h(id)}/accounts/${accountId}`, { method: "PATCH", body: data }),
  remove: (id: string, accountId: string) => api<void>(`${h(id)}/accounts/${accountId}`, { method: "DELETE" }),
  statement: (id: string, accountId: string, from?: string, to?: string) =>
    api<AccountStatement>(`${h(id)}/accounts/${accountId}/statement${query({ from, to })}`),
  transfers: (id: string, accountId?: string) =>
    api<Page<AccountTransfer>>(`${h(id)}/account-transfers${query({ account: accountId })}`),
  transfer: (id: string, data: AccountTransferInput) =>
    api<AccountTransfer>(`${h(id)}/account-transfers`, { method: "POST", body: data }),
  voidTransfer: (id: string, transferId: string) =>
    api<AccountTransfer>(`${h(id)}/account-transfers/${transferId}/void`, { method: "POST" }),
};

export const projectApi = {
  list: (id: string, status: "active" | "completed" | "all" = "all") => api<Project[]>(`${h(id)}/projects${query({ status })}`),
  get: (id: string, projectId: string) => api<Project>(`${h(id)}/projects/${projectId}`),
  create: (id: string, data: ProjectInput) => api<Project>(`${h(id)}/projects`, { method: "POST", body: data }),
  update: (id: string, projectId: string, data: ProjectInput) =>
    api<Project>(`${h(id)}/projects/${projectId}`, { method: "PATCH", body: data }),
  addLine: (id: string, projectId: string, data: CostLineInput) =>
    api<Project>(`${h(id)}/projects/${projectId}/cost-lines`, { method: "POST", body: data }),
  updateLine: (id: string, projectId: string, lineId: string, data: CostLineInput) =>
    api<Project>(`${h(id)}/projects/${projectId}/cost-lines/${lineId}`, { method: "PATCH", body: data }),
  removeLine: (id: string, projectId: string, lineId: string) =>
    api<Project>(`${h(id)}/projects/${projectId}/cost-lines/${lineId}`, { method: "DELETE" }),
  addMilestone: (id: string, projectId: string, data: MilestoneInput) =>
    api<Project>(`${h(id)}/projects/${projectId}/milestones`, { method: "POST", body: data }),
  updateMilestone: (id: string, projectId: string, milestoneId: string, data: MilestoneInput) =>
    api<Project>(`${h(id)}/projects/${projectId}/milestones/${milestoneId}`, { method: "PATCH", body: data }),
  removeMilestone: (id: string, projectId: string, milestoneId: string) =>
    api<Project>(`${h(id)}/projects/${projectId}/milestones/${milestoneId}`, { method: "DELETE" }),
  pay: (id: string, projectId: string, data: ProjectPaymentInput) =>
    api<Project>(`${h(id)}/projects/${projectId}/payments`, { method: "POST", body: data }),
  voidPayment: (id: string, projectId: string, txnId: string) =>
    api<Project>(`${h(id)}/projects/${projectId}/payments/${txnId}/void`, { method: "POST" }),
  contractors: (id: string) => api<Contractor[]>(`${h(id)}/contractors`),
  addContractor: (id: string, data: Partial<Contractor>) =>
    api<Contractor>(`${h(id)}/contractors`, { method: "POST", body: data }),
  updateContractor: (id: string, contractorId: string, data: Partial<Contractor>) =>
    api<Contractor>(`${h(id)}/contractors/${contractorId}`, { method: "PATCH", body: data }),
};

export const supportApi = {
  summary: (id: string, from?: string, to?: string) => api<SupportSummary>(`${h(id)}/support/summary${query({ from, to })}`),
  contributors: (id: string) => api<Contributor[]>(`${h(id)}/support/contributors`),
  addContributor: (id: string, data: Partial<Contributor>) =>
    api<Contributor>(`${h(id)}/support/contributors`, { method: "POST", body: data }),
  updateContributor: (id: string, contributorId: string, data: Partial<Contributor>) =>
    api<Contributor>(`${h(id)}/support/contributors/${contributorId}`, { method: "PATCH", body: data }),
  transfers: (id: string, filters: TransferFilters = {}) => api<Transfer[]>(`${h(id)}/support/transfers${query(filters)}`),
  transfer: (id: string, transferId: string) => api<Transfer>(`${h(id)}/support/transfers/${transferId}`),
  create: (id: string, data: TransferInput) => api<Transfer>(`${h(id)}/support/transfers`, { method: "POST", body: data }),
  update: (id: string, transferId: string, data: Partial<TransferInput> & { version?: number }) =>
    api<Transfer>(`${h(id)}/support/transfers/${transferId}`, { method: "PATCH", body: data }),
  receive: (id: string, transferId: string, data: { received_date: string; amount?: string; received_by_id?: string | null; note?: string }) =>
    api<Transfer>(`${h(id)}/support/transfers/${transferId}/receipts`, { method: "POST", body: data }),
  voidReceipt: (id: string, transferId: string, receiptId: string) =>
    api<Transfer>(`${h(id)}/support/transfers/${transferId}/receipts/${receiptId}/void`, { method: "POST" }),
  markSent: (id: string, transferId: string, sentOn?: string) =>
    api<Transfer>(`${h(id)}/support/transfers/${transferId}/mark-sent`, { method: "POST", body: { sent_on: sentOn || null } }),
  cancel: (id: string, transferId: string, reason = "") =>
    api<Transfer>(`${h(id)}/support/transfers/${transferId}/cancel`, { method: "POST", body: { reason } }),
};

// ---- Help assistant (built-in answers, no AI) ----------------------------------

export type HelpTopicRef = { id: string; title: string; link: string };
export type HelpAnswer = { answer: string; topic: HelpTopicRef | null; related: HelpTopicRef[]; source: string };

export const assistantApi = {
  suggestions: (id: string) => api<{ suggestions: HelpTopicRef[] }>(`${h(id)}/assistant`),
  ask: (id: string, question: string) => api<HelpAnswer>(`${h(id)}/assistant`, { method: "POST", body: { question } }),
};

export const notificationApi = {
  list: (id: string) => api<Page<AppNotification> & { unread: number }>(`${h(id)}/notifications?page_size=20`),
  read: (id: string, notificationId: string) =>
    api<{ updated: number }>(`${h(id)}/notifications/${notificationId}/read`, { method: "POST" }),
  readAll: (id: string) => api<{ updated: number }>(`${h(id)}/notifications/read-all`, { method: "POST" }),
};

export const invitationApi = {
  preview: (token: string) => api<InvitationPreview>(`/invitations/${token}`),
  accept: (token: string) => api<Household>(`/invitations/${token}/accept`, { method: "POST" }),
};

// ---- Reports & exports (Phase 11) -----------------------------------------

export type ReportKind = "text" | "money" | "int" | "percent" | "date" | "month";
export type ReportColumn = { key: string; label: string; kind: ReportKind };
export type ReportCell = string | number | null;
export type ReportSection = {
  title: string;
  columns: ReportColumn[];
  rows: Record<string, ReportCell>[];
  total: Record<string, ReportCell> | null;
  note: string;
};
export type ReportFigure = { label: string; value: ReportCell; kind: ReportKind; hint: string };
export type Report = {
  type: string;
  title: string;
  from: string;
  to: string;
  summary: ReportFigure[];
  sections: ReportSection[];
  notes: string[];
  row_count: number;
};
export type ReportOption = "flow" | "opening" | "by";
export type ReportSpec = {
  key: string;
  title: string;
  group: string;
  description: string;
  options: ReportOption[];
  available: boolean;
};
export type ReportParams = { from: string; to: string; flow?: string; opening?: string; by?: string };
export type ExportFormat = "PDF" | "XLSX" | "CSV";
export type ExportJob = {
  id: string;
  report_type: string;
  title: string;
  format: ExportFormat;
  format_label: string;
  params: Record<string, unknown>;
  status: "QUEUED" | "RUNNING" | "DONE" | "FAILED" | "EXPIRED";
  status_label: string;
  file_name: string;
  size: number;
  row_count: number;
  created_at: string;
  finished_at: string | null;
  expires_at: string | null;
  error: string;
  download_url: string | null;
};

export const reportApi = {
  catalog: (id: string) => api<ReportSpec[]>(`${h(id)}/reports`),
  get: (id: string, key: string, params: ReportParams) => api<Report>(`${h(id)}/reports/${key}${query(params)}`),
  exports: (id: string) => api<ExportJob[]>(`${h(id)}/exports`),
  createExport: (
    id: string,
    data: { report_type: string; format: ExportFormat; from: string; to: string; options?: Record<string, string> },
  ) => api<ExportJob>(`${h(id)}/exports`, { method: "POST", body: data }),
};

// ---- Repeating payments & reminders (Phase 12) ------------------------------

export type Frequency = "DAILY" | "WEEKLY" | "MONTHLY" | "YEARLY";
export type RuleStatus = "ACTIVE" | "PAUSED" | "ENDED";
export type RecurringRule = {
  id: string;
  target_type: Kind;
  description: string;
  amount: string;
  amount_varies: boolean;
  category: Ref | null;
  subcategory: Ref | null;
  payment_method: Ref | null;
  paid_by_person: Ref | null;
  nature: string;
  frequency: Frequency;
  interval: number;
  by_weekday: number | null;
  by_month_day: number | null;
  by_month: number | null;
  start_date: string;
  end_date: string | null;
  status: RuleStatus;
  remind_days_before: number | null;
  schedule_text: string;
  next_due: string | null;
  version: number;
};
export type RuleInput = {
  target_type?: Kind;
  description: string;
  amount: string;
  amount_varies: boolean;
  category_id: string;
  subcategory_id?: string | null;
  payment_method_id?: string | null;
  paid_by_person_id?: string | null;
  nature?: string;
  frequency: Frequency;
  interval: number;
  by_weekday?: number | null;
  by_month_day?: number | null;
  by_month?: number | null;
  start_date: string;
  end_date?: string | null;
  remind_days_before?: number | null;
  version?: number;
};
export type UpcomingItem = {
  id: string;
  rule_id: string;
  description: string;
  target_type: Kind;
  amount_varies: boolean;
  frequency: Frequency;
  category: Ref | null;
  schedule_text: string;
  due_date: string;
  expected_amount: string;
  status: "UPCOMING" | "CONFIRMED" | "SKIPPED";
  transaction_id: string | null;
  acted_at: string | null;
};
export type NotificationPref = { type: string; label: string; description: string; in_app: boolean; email: boolean };

export const recurringApi = {
  rules: (id: string) => api<RecurringRule[]>(`${h(id)}/recurring-rules`),
  create: (id: string, data: RuleInput) => api<RecurringRule>(`${h(id)}/recurring-rules`, { method: "POST", body: data }),
  update: (id: string, ruleId: string, data: Partial<RuleInput>) =>
    api<RecurringRule>(`${h(id)}/recurring-rules/${ruleId}`, { method: "PATCH", body: data }),
  action: (id: string, ruleId: string, action: "pause" | "resume" | "end") =>
    api<RecurringRule>(`${h(id)}/recurring-rules/${ruleId}/${action}`, { method: "POST" }),
  upcoming: (id: string, params: { from?: string; to?: string; status?: string } = {}) =>
    api<UpcomingItem[]>(`${h(id)}/upcoming${query(params)}`),
  confirm: (id: string, itemId: string, data: { amount?: string; txn_date?: string; payment_method_id?: string | null }) =>
    api<UpcomingItem>(`${h(id)}/upcoming/${itemId}/confirm`, { method: "POST", body: data }),
  skip: (id: string, itemId: string) => api<UpcomingItem>(`${h(id)}/upcoming/${itemId}/skip`, { method: "POST" }),
};

export const preferenceApi = {
  get: (id: string) => api<NotificationPref[]>(`${h(id)}/notification-preferences`),
  put: (id: string, rows: NotificationPref[]) =>
    api<NotificationPref[]>(`${h(id)}/notification-preferences`, { method: "PUT", body: rows }),
};

// ---- Plans, support access and the Super Admin console (Phase 13) ------------

export type PlanFeatureRow = {
  code: string;
  label: string;
  kind: "limit" | "switch";
  unit?: string;
  enabled: boolean;
  /** null = no limit */
  limit: number | null;
  /** Only in a household's summary: what is used now (limits only). */
  used?: number | null;
};

export type SubscriptionSummary = {
  plan: { code: string; name: string };
  status: "ACTIVE" | "TRIALING" | "PAST_DUE" | "CANCELLED" | "EXPIRED";
  current_period_start: string;
  current_period_end: string | null;
  features: PlanFeatureRow[];
};

export type Plan = {
  id: string;
  code: string;
  name: string;
  description: string;
  price_monthly: string | null;
  price_yearly: string | null;
  is_public: boolean;
  is_default: boolean;
  features: PlanFeatureRow[];
};

export type SupportGrant = {
  id: string;
  household_id: string;
  reason: string;
  status: "REQUESTED" | "ACTIVE" | "REJECTED" | "REVOKED" | "EXPIRED";
  hours: number;
  requested_by: string;
  decided_by: string | null;
  decided_at: string | null;
  expires_at: string | null;
  ended_at: string | null;
  views: number;
  created_at: string;
};

export type BillingPeriod = "MONTHLY" | "YEARLY";

export type UpgradeRequest = {
  id: string;
  plan_code: string;
  plan_name: string;
  billing_period: BillingPeriod;
  period_label: string;
  amount: string;
  status: "PENDING" | "APPROVED" | "DECLINED" | "CANCELLED";
  status_label: string;
  requested_by_name: string;
  contact_phone: string;
  note: string;
  admin_note: string;
  period_end: string | null;
  created_at: string;
  decided_at: string | null;
};

export type HowToPay = { upi_id: string; payee_name: string; bank_details: string; contact_email: string };

export const subscriptionApi = {
  get: (id: string) => api<SubscriptionSummary>(`${h(id)}/subscription`),
  plans: () => api<Plan[]>("/plans"),
  upgrades: (id: string) =>
    api<{ requests: UpgradeRequest[]; how_to_pay: HowToPay }>(`${h(id)}/subscription/upgrade-requests`),
  requestUpgrade: (
    id: string,
    data: { plan_code: string; billing_period: BillingPeriod; contact_phone?: string; note?: string },
  ) => api<UpgradeRequest>(`${h(id)}/subscription/upgrade-requests`, { method: "POST", body: data }),
  cancelUpgrade: (id: string, requestId: string) =>
    api<UpgradeRequest>(`${h(id)}/subscription/upgrade-requests/${requestId}/cancel`, { method: "POST" }),
};

export const supportAccessApi = {
  list: (id: string) => api<SupportGrant[]>(`${h(id)}/support-access`),
  act: (id: string, grantId: string, action: "approve" | "reject" | "revoke", hours?: number) =>
    api<SupportGrant>(`${h(id)}/support-access/${grantId}/${action}`, {
      method: "POST",
      body: hours ? { hours } : {},
    }),
};

export type AdminMetrics = {
  users: number;
  users_verified: number;
  users_suspended: number;
  signups_30d: number;
  households: number;
  households_active_30d: number;
  households_suspended: number;
  households_by_plan: Record<string, number>;
  transactions: number;
  households_new_30d: number;
  households_deletion_pending: number;
  households_paid: number;
  upgrades_pending: number;
  upgrades_approved_30d: number;
  trend: { month: string; users: number; households: number; entries: number }[];
};
export type AdminHousehold = {
  id: string;
  name: string;
  status: Household["status"];
  created_at: string;
  members: number;
  transactions: number;
  last_activity: string | null;
  plan_code: string | null;
  plan_name: string | null;
};
export type AdminUser = {
  id: string;
  email: string;
  full_name: string;
  status: "ACTIVE" | "SUSPENDED" | "DELETED";
  is_email_verified: boolean;
  is_platform_admin: boolean;
  date_joined: string;
  last_login: string | null;
  households: number;
  admin_of: number;
};
export type AdminAuditRow = {
  id: number;
  created_at: string;
  action: string;
  actor_user_id: string | null;
  actor_email: string | null;
  actor_type: string;
  household_id: string | null;
  entity_type: string;
  ip: string | null;
};
export type PlanInput = {
  name?: string;
  description?: string;
  price_monthly?: string | null;
  price_yearly?: string | null;
  is_public?: boolean;
  features?: { code: string; enabled: boolean; limit: number | null }[];
};

export type AdminUpgradeRequest = {
  id: string;
  household_id: string;
  household_name: string;
  plan_code: string;
  plan_name: string;
  billing_period: BillingPeriod;
  amount: string;
  status: UpgradeRequest["status"];
  requested_by_name: string;
  contact_phone: string;
  note: string;
  payment_reference: string;
  admin_note: string;
  period_end: string | null;
  created_at: string;
  decided_at: string | null;
};

export const adminApi = {
  twoFactorStatus: () => api<{ enabled: boolean }>("/admin/2fa"),
  twoFactorSetup: () =>
    api<{ secret: string; otpauth_uri: string; qr_svg: string }>("/admin/2fa", { method: "POST" }),
  verify: (code: string) => api<{ access: string }>("/admin/2fa/verify", { method: "POST", body: { code } }),
  metrics: () => api<AdminMetrics>("/admin/metrics"),
  households: (q = "") => api<AdminHousehold[]>(`/admin/households${query({ q })}`),
  householdStatus: (hid: string, action: "suspend" | "reactivate", reason: string) =>
    api<{ status: string }>(`/admin/households/${hid}/${action}`, { method: "POST", body: { reason } }),
  changePlan: (hid: string, data: { plan_code: string; current_period_end?: string | null; note?: string }) =>
    api<unknown>(`/admin/households/${hid}/subscription`, { method: "PATCH", body: data }),
  grants: (hid: string) => api<SupportGrant[]>(`/admin/households/${hid}/support-access`),
  requestAccess: (hid: string, reason: string) =>
    api<SupportGrant>(`/admin/households/${hid}/support-access`, { method: "POST", body: { reason } }),
  users: (q = "") => api<AdminUser[]>(`/admin/users${query({ q })}`),
  userStatus: (uid: string, action: "suspend" | "reactivate", reason: string) =>
    api<{ status: string }>(`/admin/users/${uid}/${action}`, { method: "POST", body: { reason } }),
  upgrades: (status: "PENDING" | "ALL" = "PENDING") =>
    api<AdminUpgradeRequest[]>(`/admin/upgrade-requests${query({ status })}`),
  approveUpgrade: (hid: string, rid: string, data: { payment_reference?: string; note?: string }) =>
    api<{ status: string; period_end: string | null }>(`/admin/households/${hid}/upgrade-requests/${rid}/approve`, {
      method: "POST",
      body: data,
    }),
  declineUpgrade: (hid: string, rid: string, note: string) =>
    api<{ status: string }>(`/admin/households/${hid}/upgrade-requests/${rid}/decline`, {
      method: "POST",
      body: { note },
    }),
  plans: () => api<Plan[]>("/admin/plans"),
  updatePlan: (planId: string, data: PlanInput) =>
    api<Plan>(`/admin/plans/${planId}`, { method: "PATCH", body: data }),
  audit: (page: number) => api<{ page: number; results: AdminAuditRow[] }>(`/admin/audit-logs${query({ page: String(page) })}`),
};

// ---- Privacy (DPDP Act 2023, Phase 14) ---------------------------------------

export type LegalInfo = {
  privacy_version: string;
  deletion_grace_days: number;
  data_location: string;
  grievance_officer: { name: string; email: string; address: string };
};

/** Download a file from the API (with the login token) and save it in the browser. */
export async function downloadFile(path: string, fallbackName: string): Promise<void> {
  const go = () =>
    fetch(`${BASE}${path}`, {
      headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : {},
      credentials: "same-origin",
    });
  let response = await go();
  if (response.status === 401 && accessToken && (await refreshSession())) response = await go();
  if (!response.ok) throw new ApiError(response.status, await response.json().catch(() => null));
  const name = response.headers.get("Content-Disposition")?.match(/filename="([^"]+)"/)?.[1] ?? fallbackName;
  const url = URL.createObjectURL(await response.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export const privacyApi = {
  legal: () => api<LegalInfo>("/legal"),
  exportHousehold: (id: string) => downloadFile(`${h(id)}/data-export`, "family-finance-data.zip"),
  requestDeletion: (id: string, confirm_name: string) =>
    api<Household>(`${h(id)}/delete-request`, { method: "POST", body: { confirm_name } }),
  cancelDeletion: (id: string) => api<Household>(`${h(id)}/delete-cancel`, { method: "POST" }),
  exportMe: () => downloadFile("/me/data-export", "my-account-data.json"),
  deleteAccount: (password: string) =>
    api<{ erase_on: string }>("/me/delete-account", { method: "POST", body: { password } }),
};
