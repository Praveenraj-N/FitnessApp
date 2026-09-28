import { expect, test } from "@playwright/test";

import { buyPremium, noSeriousA11yViolations, verifiedMember } from "./helpers";

test("free accounts see what Premium adds; the test checkout unlocks it", async ({ page }) => {
  await verifiedMember(page, "premium");

  // Free: premium features explain themselves instead of failing.
  await page.goto("/coach");
  await expect(page.getByRole("heading", { name: "Ask FitCoach with Premium" })).toBeVisible();
  await expect(page.getByLabel("Message FitCoach")).toBeDisabled();
  await page.goto("/nutrition/scan");
  await expect(page.getByRole("heading", { name: "Scan your plate with Premium" })).toBeVisible();
  await page.goto("/meal-plans");
  await expect(page.getByRole("link", { name: /South Indian vegetarian/ })).toBeVisible();
  await page.getByRole("link", { name: /Non-vegetarian, muscle gain/ }).click();
  await expect(page.getByRole("heading", { name: "This plan is part of Premium" })).toBeVisible();

  await page.goto("/premium");
  await expect(page.getByText("Test mode: checkout is simulated")).toBeVisible();
  await noSeriousA11yViolations(page);
  await buyPremium(page, "Premium yearly");
  await expect(page.getByText(/Renews on/)).toBeVisible();

  // Billing: plan, payment and a downloadable receipt.
  await page.goto("/settings/billing");
  await expect(page.getByText("Premium yearly")).toBeVisible();
  await expect(page.getByRole("table", { name: "Payment history" })).toContainText("Paid");
  const receipt = page.waitForEvent("download");
  await page.getByRole("button", { name: "Receipt" }).click();
  expect((await receipt).suggestedFilename()).toMatch(/^FT-\d{6}-[0-9A-F]{8}\.pdf$/);
  await noSeriousA11yViolations(page);

  // Meal plan: follow, then log today's breakfast to the diary.
  await page.goto("/meal-plans/south-indian-veg-balanced");
  await page.getByRole("button", { name: "Follow this plan" }).click();
  await expect(page.getByText("You're following this plan")).toBeVisible();
  await page.goto("/meal-plans");
  await expect(page.getByRole("heading", { name: /^Today: day 1 of/ })).toBeVisible();
  await page.getByRole("button", { name: "Log breakfast to diary" }).click();
  await expect(page.getByText(/Added \d+ foods to breakfast/)).toBeVisible();
  await noSeriousA11yViolations(page);
  await page.goto("/nutrition");
  await expect(
    page
      .getByRole("region", { name: /Breakfast/ })
      .getByText("Idli")
      .first(),
  ).toBeVisible();

  // Reports: a weekly PDF.
  await page.goto("/progress/reports");
  await page.getByRole("button", { name: "Create report" }).click();
  const report = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download" }).click({ timeout: 15_000 });
  expect((await report).suggestedFilename()).toMatch(/^fittrack-weekly-.*\.pdf$/);

  // Cancelling keeps Premium until the period ends.
  await page.goto("/settings/billing");
  await page.getByRole("button", { name: "Cancel Premium" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Cancel Premium" }).click();
  await expect(page.getByText(/Cancelled: Premium ends on/)).toBeVisible();
  await page.goto("/coach");
  await expect(page.getByLabel("Message FitCoach")).toBeEnabled();
});
