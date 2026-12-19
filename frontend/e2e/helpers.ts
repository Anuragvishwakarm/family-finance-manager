import { expect, type Page } from "@playwright/test";

export const PASSWORD = "E2e-Family-Money-26";
const MAILPIT = process.env.MAILPIT_URL ?? "http://localhost:8025";

export function uniqueEmail(tag: string) {
  return `e2e-${tag}-${Date.now()}-${Math.floor(Math.random() * 1e4)}@example.com`;
}

/** Wait for an email to `to` and return the first link in it that contains `part`. */
export async function linkFromEmail(to: string, part: string): Promise<string> {
  for (let i = 0; i < 40; i++) {
    const res = await fetch(`${MAILPIT}/api/v1/search?query=${encodeURIComponent(`to:"${to}"`)}`);
    const data = (await res.json()) as { messages: { ID: string }[] };
    for (const m of data.messages ?? []) {
      const msg = (await (await fetch(`${MAILPIT}/api/v1/message/${m.ID}`)).json()) as { Text: string };
      const link = msg.Text.match(/https?:\/\/\S+/g)?.find((l) => l.includes(part));
      if (link) return link.replace(/^https?:\/\/[^/]+/, "");
    }
    await new Promise((r) => setTimeout(r, 500));
  }
  throw new Error(`No email with "${part}" for ${to}`);
}

/** Collect browser errors so every test can assert the page had none. */
export function watchErrors(page: Page) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(`pageerror: ${e.message}`));
  page.on("console", (m) => {
    if (m.type() === "error" && !/status of (401|403|404|409|422)/.test(m.text())) errors.push(m.text());
  });
  return errors;
}

export async function noSideways(page: Page) {
  const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(over, "page scrolls sideways").toBeLessThanOrEqual(0);
}

export async function register(page: Page, name: string, email: string, path = "/register") {
  await page.goto(path);
  await page.getByLabel("Your name").fill(name);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByLabel(/I have read the/).check();
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/check-email/);
  await page.goto(await linkFromEmail(email, "verify-email"));
  await expect(page.getByRole("heading", { name: "Email verified" })).toBeVisible();
}

export async function login(page: Page, email: string, password = PASSWORD) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  const answered = page.waitForResponse((r) => r.url().includes("/api/v1/auth/login"));
  await page.getByRole("button", { name: /^Log in$/ }).click();
  expect((await answered).status(), "login failed").toBe(200);
  await page.waitForURL((url) => !url.pathname.startsWith("/login"));
}

/** On a phone the sidebar is a drawer behind the menu button. */
export async function openNav(page: Page, label: string) {
  const menu = page.getByRole("button", { name: "Open menu" });
  if (await menu.isVisible()) await menu.click();
  await page.getByRole("link", { name: label, exact: true }).first().click();
}

/** Open a Super Admin console section (the sidebar is a slide-in menu on phones). */
export async function openConsoleSection(page: Page, name: string) {
  // Wait until the console is open (after the 6-digit code), then use the menu on phones.
  await expect(page.getByRole("button", { name: "Refresh" })).toBeVisible();
  const menu = page.getByRole("button", { name: "Open menu" });
  if (await menu.isVisible()) await menu.click();
  await page
    .getByRole("navigation", { name: "Console sections" })
    .getByRole("button", { name: new RegExp(`^${name}`) })
    .click();
  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
}
