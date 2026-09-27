import { expect, test } from "@playwright/test";

import { completeOnboarding, linkFromEmail, logOut, PASSWORD, register, uniqueEmail } from "./helpers";

test("signed-out visitors are sent to login, then back where they were going", async ({ page }) => {
  const email = uniqueEmail("guard");
  await register(page, email);
  await completeOnboarding(page);
  await logOut(page);

  await page.goto("/settings/account");
  await expect(page).toHaveURL(/\/login\?next=%2Fsettings%2Faccount$/);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page).toHaveURL(/\/settings\/account$/);
});

test("users who haven't onboarded are sent to onboarding", async ({ page }) => {
  await register(page, uniqueEmail("unonboarded"));
  await page.goto("/dashboard");
  await expect(page).toHaveURL(/\/onboarding$/);
});

test("an expired access token is refreshed without the user noticing", async ({ page }) => {
  await register(page, uniqueEmail("refresh"));
  await completeOnboarding(page);
  await page.context().clearCookies({ name: "ft_access" });
  await page.reload();
  await expect(page.getByRole("heading", { name: /Today.s meals/ })).toBeVisible();
});

test("forgot and reset password", async ({ page }) => {
  const email = uniqueEmail("reset");
  await register(page, email);
  await page.context().clearCookies();

  await page.goto("/forgot-password");
  await page.getByLabel("Email").fill(email);
  await page.getByRole("button", { name: "Send reset link" }).click();
  await expect(page.getByRole("heading", { name: "Check your email" })).toBeVisible();

  const link = await linkFromEmail(email, /Reset your/);
  await page.goto(link);
  await page.getByLabel("New password").fill("short");
  await page.getByRole("button", { name: "Save new password" }).click();
  await expect(page.getByText("Use at least 10 characters.")).toBeVisible();
  await page.getByLabel("New password").fill("a-brand-new-passphrase");
  await page.getByRole("button", { name: "Save new password" }).click();
  await expect(page.getByRole("heading", { name: "Password updated" })).toBeVisible();

  // Reset links work once.
  await page.goto(link);
  await page.getByLabel("New password").fill("yet-another-passphrase");
  await page.getByRole("button", { name: "Save new password" }).click();
  await expect(page.getByRole("heading", { name: "This link has expired" })).toBeVisible();

  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page.getByText("Incorrect email or password.")).toBeVisible();
  await page.getByLabel("Password", { exact: true }).fill("a-brand-new-passphrase");
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page).toHaveURL(/\/onboarding$/);
});

test("forgot password gives the same answer for unknown emails", async ({ page }) => {
  await page.goto("/forgot-password");
  await page.getByLabel("Email").fill(uniqueEmail("nobody"));
  await page.getByRole("button", { name: "Send reset link" }).click();
  await expect(page.getByRole("heading", { name: "Check your email" })).toBeVisible();
});
