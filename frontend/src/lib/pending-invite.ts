/**
 * Remembers an invitation link while the person signs up and verifies their
 * email (which may happen in another tab), so they land back on it afterwards.
 */
const KEY = "ffm.pendingInvite";

export function rememberInvite(token: string) {
  try {
    localStorage.setItem(KEY, token);
  } catch {}
}

export function takePendingInvite(): string | null {
  try {
    const token = localStorage.getItem(KEY);
    localStorage.removeItem(KEY);
    return token;
  } catch {
    return null;
  }
}

export function forgetInvite() {
  try {
    localStorage.removeItem(KEY);
  } catch {}
}

/** Only allow in-app paths as ?next= targets (never another website). */
export function safeNext(next: string | null): string | null {
  return next && next.startsWith("/") && !next.startsWith("//") ? next : null;
}
