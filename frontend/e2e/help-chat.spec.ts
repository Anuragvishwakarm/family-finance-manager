/** The Help chat: built-in answers (no AI) with a link to the right page. */
import { expect, test, type Page } from "@playwright/test";

import { login, noSideways, register, uniqueEmail, watchErrors } from "./helpers";

test.describe.configure({ mode: "serial" });

let page: Page;
let errors: string[] = [];

test.beforeAll(async ({ browser }) => {
  page = await browser.newPage();
  errors = watchErrors(page);
  const admin = uniqueEmail("help");
  await register(page, "Meera Iyer", admin);
  await login(page, admin);
  await page.getByLabel("Household name").fill(`Iyer Family ${Date.now() % 100000}`);
  await page.getByRole("button", { name: "Create household" }).click();
  await expect(page.getByRole("heading", { name: "Welcome, Meera" })).toBeVisible();
});

test.afterAll(async () => {
  expect(errors, errors.join("\n")).toEqual([]);
  await page.close();
});

test("Ask a question, open the page it links to, and get topics for unknown questions", async () => {
  await page.getByRole("button", { name: "Ask for help" }).click();
  const chat = page.getByRole("dialog", { name: "Help" });
  await expect(chat.getByRole("button", { name: "Set a budget" })).toBeVisible();
  await noSideways(page);

  const box = chat.getByLabel("Your question");
  await box.fill("bijli bill kaise pay kare");
  await box.press("Enter");
  await expect(chat.getByText(/add each bill you pay regularly/)).toBeVisible();

  await box.fill("hello");
  await box.press("Enter");
  await expect(chat.getByText(/couldn't find that/)).toBeVisible();

  // A topic chip asks that question.
  await chat.getByRole("button", { name: "Loans and EMI" }).last().click();
  await expect(chat.getByText(/makes the EMI schedule/)).toBeVisible();
  await chat.getByRole("button", { name: /Open loans and emi/ }).click();
  await expect(chat).toBeHidden();
  await expect(page).toHaveURL(/\/loans$/);
});
