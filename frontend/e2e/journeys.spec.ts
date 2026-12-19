/**
 * The main user journeys from the design (part 4), in a real browser.
 * Each run makes brand-new people and a brand-new household, so it can be
 * repeated against the same database.
 */
import { expect, test, type Page } from "@playwright/test";

import { linkFromEmail, login, noSideways, PASSWORD, register, uniqueEmail, watchErrors } from "./helpers";

test.describe.configure({ mode: "serial" });

let admin = "";
let householdUrl = "";
let errors: string[] = [];
let page: Page;

test.beforeAll(async ({ browser }) => {
  page = await browser.newPage();
  errors = watchErrors(page);
});

test.afterAll(async () => {
  expect(errors, errors.join("\n")).toEqual([]);
  await page.close();
});

test("W1: sign up (with privacy consent), verify email, create a household", async () => {
  admin = uniqueEmail("admin");
  // Consent is required: the form refuses without the box ticked.
  await page.goto("/register");
  await page.getByLabel("Your name").fill("Asha Iyer");
  await page.getByLabel("Email").fill(admin);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByText("Please read and accept the privacy notice")).toBeVisible();

  await register(page, "Asha Iyer", admin);
  await login(page, admin);
  await expect(page).toHaveURL(/onboarding/);
  await page.getByLabel("Household name").fill("Iyer Family");
  await page.getByRole("button", { name: "Create household" }).click();
  await expect(page.getByRole("heading", { name: "Welcome, Asha" })).toBeVisible();
  householdUrl = new URL(page.url()).pathname.replace(/\/$/, "");
  await expect(page.getByText("Money overview")).toBeVisible();
  await noSideways(page);
});

test("W3: add a daily expense from the + button", async () => {
  await page.getByRole("button", { name: "Add expense" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Amount (₹)").fill("349");
  const category = dialog.getByLabel("Category");
  const firstReal = await category.locator("option").nth(1).getAttribute("value");
  await category.selectOption(firstReal!);
  await dialog.getByRole("button", { name: "More details" }).click();
  await dialog.getByLabel("Note").fill("Vegetables from the market");
  await dialog.getByRole("button", { name: /^Save/ }).click();
  await expect(dialog).toBeHidden();
  await page.goto(`${householdUrl}/expenses`);
  // The list is a table on laptops and cards on phones: check the one on screen.
  await expect(page.getByText("Vegetables from the market").locator("visible=true").first()).toBeVisible();
  await expect(page.getByText("₹349").locator("visible=true").first()).toBeVisible();
});

test("W2: invite a family member, who signs up from the email and joins", async ({ browser }) => {
  const member = uniqueEmail("member");
  await page.goto(`${householdUrl}/members`);
  await page.getByRole("button", { name: "Invite member" }).first().click();
  await page.getByRole("textbox", { name: "Email" }).fill(member);
  await page.getByRole("button", { name: "Send invitation" }).click();
  await expect(page.getByText(member).locator("visible=true").first()).toBeVisible();

  const invitee = await browser.newPage();
  const inviteeErrors = watchErrors(invitee);
  const link = await linkFromEmail(member, "/invite/");
  await invitee.goto(link);
  await expect(invitee.getByRole("heading", { name: "Join Iyer Family" })).toBeVisible();
  await invitee.getByRole("link", { name: "Create an account to join" }).click();
  await expect(invitee).toHaveURL(/register/);
  await register(invitee, "Ravi Iyer", member, invitee.url().replace(/^https?:\/\/[^/]+/, ""));
  await login(invitee, member);
  await invitee.goto(link);
  await invitee.getByRole("button", { name: /Join|Accept/ }).click();
  await expect(invitee.getByRole("heading", { name: /Welcome, Ravi/ })).toBeVisible();
  expect(inviteeErrors).toEqual([]);
  await invitee.close();
});

test("W13: export the monthly report as a PDF", async () => {
  await page.goto(`${householdUrl}/reports`);
  await page.getByRole("button", { name: "PDF" }).click();
  const recent = page.getByText("Your recent files");
  await expect(recent).toBeVisible();
  const download = page.waitForEvent("download");
  await page.getByRole("link", { name: "Download" }).first().click();
  expect((await download).suggestedFilename()).toMatch(/\.pdf$/);
});

test("Privacy: download all household data, then delete and cancel", async () => {
  await page.goto(`${householdUrl}/settings`);
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download all data" }).click();
  expect((await download).suggestedFilename()).toMatch(/family-finance-data-.*\.zip$/);

  await page.getByRole("button", { name: "Delete household" }).click();
  const dialog = page.getByRole("dialog");
  const confirm = dialog.getByRole("button", { name: "Delete household" });
  await expect(confirm).toBeDisabled();
  await dialog.getByLabel(/Type .* to confirm/).fill("Iyer Family");
  await confirm.click();
  await expect(page.getByText(/This household will be erased on/).first()).toBeVisible();
  await page.getByRole("button", { name: "Cancel deletion" }).click();
  await expect(page.getByText(/This household will be erased on/)).toHaveCount(0);
});

test("Every screen opens without errors and fits the screen", async () => {
  const screens = [
    "", "/income", "/expenses", "/transactions", "/categories", "/recurring", "/bills", "/budgets",
    "/loans", "/projects", "/support", "/reports", "/members", "/people", "/roles", "/activity",
    "/settings", "/profile",
  ];
  for (const s of screens) {
    await page.goto(`${householdUrl}${s}`);
    await expect(page.locator("main h1").first()).toBeVisible();
    await page.waitForLoadState("networkidle");
    await noSideways(page);
  }
  await page.goto("/privacy");
  await expect(page.getByRole("heading", { name: "Grievance Officer" })).toBeVisible();
  await noSideways(page);
});
