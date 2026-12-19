/**
 * Money accounts and upgrading from Free (Phase 15 additions):
 * add accounts, record an expense from one, move money, read the statement;
 * then ask for Premium and (with staff credentials) approve it in the console.
 */
import { expect, test, type Page } from "@playwright/test";

import { login, noSideways, openConsoleSection, openNav, register, uniqueEmail, watchErrors } from "./helpers";
import { totp } from "./totp";

test.describe.configure({ mode: "serial" });

let page: Page;
let errors: string[] = [];
let hh = "";
let family = "";

test.beforeAll(async ({ browser }) => {
  page = await browser.newPage();
  errors = watchErrors(page);
  const admin = uniqueEmail("accounts");
  family = `Rao Family ${Date.now() % 100000}`;
  await register(page, "Kiran Rao", admin);
  await login(page, admin);
  await page.getByLabel("Household name").fill(family);
  await page.getByRole("button", { name: "Create household" }).click();
  await expect(page.getByRole("heading", { name: "Welcome, Kiran" })).toBeVisible();
  hh = new URL(page.url()).pathname.replace(/\/$/, "");
});

test.afterAll(async () => {
  expect(errors, errors.join("\n")).toEqual([]);
  await page.close();
});

async function addAccount(kind: string, name: string, opening: string) {
  await page.getByRole("button", { name: /Add (your first )?account/ }).first().click();
  const d = page.getByRole("dialog");
  await d.getByLabel("Type").selectOption(kind);
  await d.getByLabel("Name").fill(name);
  await d.getByLabel(/on the start date/).fill(opening);
  await d.getByRole("button", { name: "Add account" }).click();
  await expect(d).toBeHidden();
}

test("Accounts: balances, an expense from an account, moving money", async () => {
  // Accounts is an optional module (FEATURE_ACCOUNTS on the server, off by default).
  test.skip(!process.env.E2E_ACCOUNTS, "set E2E_ACCOUNTS=1 when the server runs with FEATURE_ACCOUNTS=true");
  await openNav(page, "Accounts");
  await expect(page.getByText("No accounts yet", { exact: true })).toBeVisible();
  await addAccount("BANK", "Canara Savings", "20000");
  await addAccount("CASH", "Cash at home", "1000");

  // An expense paid in cash lowers the cash balance.
  await page.getByRole("button", { name: "Add expense" }).first().click();
  const d = page.getByRole("dialog");
  await d.getByLabel("Amount (₹)").fill("300");
  const category = d.getByLabel("Category");
  await category.selectOption((await category.locator("option").nth(1).getAttribute("value"))!);
  await d.getByLabel("From account").selectOption({ label: "Cash at home" });
  await d.getByRole("button", { name: /^Save/ }).click();
  await expect(d).toBeHidden();

  await page.getByRole("button", { name: "Move money" }).click();
  const m = page.getByRole("dialog");
  await m.getByLabel("From").selectOption({ label: "Canara Savings" });
  await m.getByLabel("To").selectOption({ label: "Cash at home" });
  await m.getByLabel("Amount (₹)").fill("2000");
  await m.getByLabel("Note").fill("ATM withdrawal");
  await m.getByRole("button", { name: "Move money" }).click();
  await expect(m).toBeHidden();

  await expect(page.getByText("₹2,700").locator("visible=true").first()).toBeVisible(); // 1000 - 300 + 2000
  await expect(page.getByText("₹18,000").locator("visible=true").first()).toBeVisible();
  await expect(page.getByText("₹20,700").locator("visible=true").first()).toBeVisible(); // money you have
  await noSideways(page);

  await page.getByRole("link", { name: /Cash at home/ }).click();
  await expect(page.getByText("ATM withdrawal").locator("visible=true").first()).toBeVisible();
  await expect(page.getByText("+₹2,000").locator("visible=true").first()).toBeVisible();
  await noSideways(page);
});

test("Plans: compare, ask for Premium, cancel and ask again", async () => {
  await openNav(page, "Plans & pricing");
  await expect(page.getByRole("heading", { name: "Premium" })).toBeVisible();
  await page.getByRole("radio", { name: "Monthly" }).click();
  await expect(page.getByText("₹99").first()).toBeVisible();
  await page.getByRole("button", { name: "Upgrade to Premium" }).click();
  await page.getByRole("dialog").getByRole("radio", { name: /Yearly/ }).click();
  await page.getByRole("button", { name: "Send request" }).click();
  await expect(page.getByText("Premium (yearly) is waiting for your payment")).toBeVisible();
  await expect(page.getByText("How to pay")).toBeVisible();
  await noSideways(page);
  await page.getByRole("button", { name: "Cancel request" }).click();
  await page.getByRole("dialog").last().getByRole("button", { name: "Cancel request" }).click();
  await expect(page.getByText("is waiting for your payment")).toHaveCount(0);
  await page.getByRole("button", { name: "Upgrade to Premium" }).click();
  await page.getByRole("button", { name: "Send request" }).click();
  await expect(page.getByText("is waiting for your payment")).toBeVisible();
});

const STAFF = process.env.E2E_STAFF_EMAIL;
const SECRET = process.env.E2E_STAFF_TOTP_SECRET ?? "";

test("Super Admin approves the payment and Premium switches on", async ({ browser }) => {
  test.skip(!STAFF || !SECRET, "Set E2E_STAFF_EMAIL / E2E_STAFF_PASSWORD / E2E_STAFF_TOTP_SECRET");
  const staff = await browser.newPage();
  await login(staff, STAFF!, process.env.E2E_STAFF_PASSWORD ?? "");
  await staff.goto("/admin-console");
  await staff.getByLabel("6-digit code").fill(totp(SECRET));
  await staff.getByRole("button", { name: "Open the console" }).click();
  await openConsoleSection(staff, "Upgrades");
  const row = staff.getByRole("row", { name: new RegExp(family) }).or(staff.getByRole("listitem").filter({ hasText: family }));
  await row.locator("visible=true").getByRole("button", { name: "Approve" }).click();
  await staff.getByLabel("UPI / UTR reference").fill("UTR998877");
  await staff.getByRole("button", { name: "Payment received: approve" }).click();
  await expect(staff.getByRole("dialog")).toBeHidden();
  await staff.close();

  await page.reload();
  await expect(page.getByText(/Active until/)).toBeVisible();
  await page.goto(`${hh}/settings`);
  await expect(page.getByText("Premium plan")).toBeVisible();
});
