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

export class ApiError extends Error {
  status: number;
  code: string;
  fields: Record<string, string[]>;

  constructor(status: number, body: Partial<ApiErrorBody> | null) {
    super(body?.error?.message ?? "Something went wrong. Please try again.");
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
};

export type Member = {
  id: string;
  full_name: string;
  email: string;
  role: { code: string; name: string };
  status: "ACTIVE" | "REMOVED";
  joined_at: string;
};

export type Page<T> = { count: number; next: string | null; previous: string | null; results: T[] };

type SessionResponse = { access: string; user: User };

const BASE = "/api/v1";
let accessToken: string | null = null;
let refreshing: Promise<SessionResponse | null> | null = null;

export function setAccessToken(token: string | null) {
  accessToken = token;
}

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
  options: { method?: string; body?: unknown; retry?: boolean } = {},
): Promise<T> {
  const { method = "GET", body, retry = true } = options;
  const headers: Record<string, string> = { Accept: "application/json" };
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
  register: (data: { email: string; full_name: string; password: string }) =>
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
};

export const householdApi = {
  mine: () => api<Household[]>("/me/households"),
  create: (data: { name: string; timezone: string; fy_start_month: number }) =>
    api<Household>("/households", { method: "POST", body: data }),
  get: (id: string) => api<Household>(`/households/${id}`),
  members: (id: string) => api<Page<Member>>(`/households/${id}/members`),
};
