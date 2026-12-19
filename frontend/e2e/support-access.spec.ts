/**
 * W14: privacy-safe support access. Staff ask, the household Admin approves,
 * staff look read-only, and every page they open shows in the household's Activity.
 *
 * Needs a Super Admin with two-factor already set up:
 *   E2E_STAFF_EMAIL, E2E_STAFF_PASSWORD, E2E_STAFF_TOTP_SECRET
 */
import { expect, test } from "@playwright/test";

import { login, openConsoleSection, register, uniqueEmail, watchErrors } from "./helpers";
import { totp } from "./totp";

const STAFF = process.env.E2E_STAFF_EMAIL;
const STAFF_PASSWORD = process.env.E2E_STAFF_PASSWORD ?? "";
const SECRET = process.env.E2E_STAFF_TOTP_SECRET ?? "";

test.skip(!STAFF || !SECRET, "Set E2E_STAFF_EMAIL / E2E_STAFF_PASSWORD / E2E_STAFF_TOTP_SECRET");

test("W14: support access is asked, approved, read-only and logged", async ({ browser }) => {
  const family = await browser.newPage();
  const familyErrors = watchErrors(family);
  const owner = uniqueEmail("owner");
  const name = `Nair Family ${Date.now() % 100000}`;
  await register(family, "Meera Nair", owner);
  await login(family, owner);
  await family.getByLabel("Household name").fill(name);
  await family.getByRole("button", { name: "Create household" }).click();
  await expect(family.getByRole("heading", { name: "Welcome, Meera" })).toBeVisible();
  const hh = new URL(family.url()).pathname.replace(/\/$/, "");

  // Staff: two-factor, then ask for access.
  const staff = await browser.newPage();
  await login(staff, STAFF!, STAFF_PASSWORD);
  await staff.waitForURL(/onboarding|\/[0-9a-f-]{36}/);
  await staff.goto("/admin-console");
  await staff.getByLabel("6-digit code").fill(totp(SECRET));
  await staff.getByRole("button", { name: "Open the console" }).click();
  await expect(staff.getByRole("heading", { name: "Growth, last 12 months" })).toBeVisible();
  // Metadata only: no rupee amounts anywhere in the console.
  await expect(staff.locator("main")).not.toContainText("₹");
  await openConsoleSection(staff, "Households");
  const searched = staff.waitForResponse((r) => r.url().includes("/admin/households") && r.url().includes("Nair"));
  await staff.getByLabel("Search households by name").fill(name);
  await searched;
  const actions = staff.getByRole("button", { name: `Actions for ${name}` }).locator("visible=true");
  await actions.click();
  await staff.getByRole("menuitem", { name: "Support access" }).click();
  await staff.getByLabel("Why do you need to look?").fill("Ticket 2001: the budget page looks wrong");
  await staff.getByRole("button", { name: "Ask the Admin" }).click();
  await expect(staff.getByText("Waiting for the Admin")).toBeVisible();
  await staff.keyboard.press("Escape");

  // The household Admin approves in Settings.
  await family.goto(`${hh}/settings`);
  await expect(family.getByText("Ticket 2001: the budget page looks wrong")).toBeVisible();
  await family.getByRole("button", { name: "Allow read-only access" }).click();
  await expect(family.getByText("Can look now")).toBeVisible();

  // Staff open the household read-only (same tab: the admin session lives in memory).
  await actions.click();
  await staff.getByRole("menuitem", { name: "Support access" }).click();
  await staff.getByRole("link", { name: "Open read-only" }).click();
  await expect(staff.getByText(/Support mode: you are looking at this household read-only/)).toBeVisible();
  await expect(staff.getByRole("button", { name: "Add expense" })).toHaveCount(0);

  // The family sees every page staff opened.
  await family.goto(`${hh}/activity`);
  await expect(family.getByText("looked at a page").locator("visible=true").first()).toBeVisible();
  expect(familyErrors).toEqual([]);
});
