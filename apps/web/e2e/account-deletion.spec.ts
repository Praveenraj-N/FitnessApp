import { expect, test } from "@playwright/test";

import { linkFromEmail, noSeriousA11yViolations, PASSWORD, verifiedMember } from "./helpers";

test("delete an account, get refused at login, then restore it from the email", async ({ page }) => {
  const email = await verifiedMember(page, "delete");

  await page.goto("/settings/data");
  await page.getByRole("button", { name: "Delete my account…" }).click();
  await noSeriousA11yViolations(page);
  const form = page.getByRole("form", { name: "Delete account" });
  await form.getByLabel("Your password").fill(PASSWORD);
  await form.getByLabel("Type DELETE to confirm").fill("delete");
  await form.getByRole("button", { name: "Delete my account" }).click();
  await expect(form.getByRole("alert")).toContainText("Type DELETE in capitals");
  await form.getByLabel("Type DELETE to confirm").fill("DELETE");
  await form.getByRole("button", { name: "Delete my account" }).click();

  await expect(page).toHaveURL(/\/login\?deleted=1/);
  await expect(page.getByRole("status")).toContainText("deleted in 14 days");

  // Logging in during the grace period is refused, with a pointer to the restore link.
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page.getByText(/scheduled for deletion on .* emailed you a link/)).toBeVisible();

  // That refusal emailed a fresh link and retired the first one.
  await page.goto(await linkFromEmail(email, /account will be deleted/, 2));
  await expect(page.getByRole("heading", { name: "Restore your account" })).toBeVisible();
  await page.getByRole("button", { name: "Restore my account" }).click();
  await expect(page.getByRole("heading", { name: "Your account is back" })).toBeVisible();

  await page.getByRole("link", { name: "Log in" }).click();
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page).toHaveURL(/\/dashboard/);
});
