import { expect, test } from "@playwright/test";

import { completeOnboarding, linkFromEmail, logOut, PASSWORD, register, uniqueEmail } from "./helpers";

test("register, onboard, verify email, log out and back in", async ({ page }) => {
  const email = uniqueEmail("journey");
  await register(page, email);

  // Onboarding validates each step before moving on.
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByText("Enter your date of birth.")).toBeVisible();
  await completeOnboarding(page);

  await expect(page.getByRole("heading", { level: 1 })).toContainText("Asha");
  await expect(page.getByRole("img", { name: /kcal left of .* kcal target/ })).toBeVisible();
  await expect(page.getByText("Verify your email to unlock")).toBeVisible();

  // The link from the real verification email marks the account verified.
  await page.goto(await linkFromEmail(email, /Verify your email/));
  await expect(page.getByRole("heading", { name: "Email verified" })).toBeVisible();
  await page.getByRole("link", { name: "Go to dashboard" }).click();
  await expect(page.getByRole("heading", { name: /Today.s meals/ })).toBeVisible();
  await expect(page.getByText("Verify your email to unlock")).toHaveCount(0);

  await logOut(page);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill("wrong-password-123");
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page.getByText("Incorrect email or password.")).toBeVisible();
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page).toHaveURL(/\/dashboard$/);
});
