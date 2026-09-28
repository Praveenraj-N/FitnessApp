import { expect, test } from "@playwright/test";
import path from "node:path";

import { buyPremium, noSeriousA11yViolations, verifiedMember } from "./helpers";

const MEAL_PHOTO = path.join(__dirname, "fixtures", "progress-front.jpg");

test("scan a meal, fix what the scan got wrong, save it to the diary", async ({ page }) => {
  await verifiedMember(page, "scan");
  await buyPremium(page);
  await page.goto("/nutrition/scan");
  await expect(page.getByText(/Demo mode: detections are simulated/)).toBeVisible();
  await expect(page.getByText(/scans left today/)).toBeVisible();
  await noSeriousA11yViolations(page);

  await page.getByLabel("Choose a meal photo").setInputFiles(MEAL_PHOTO);
  await expect(page.getByRole("heading", { name: "What we found" })).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText(/Nutrition values are estimates/)).toBeVisible();
  await noSeriousA11yViolations(page);

  // Foods the database doesn't have must be resolved before saving; nothing is guessed.
  const save = page.getByRole("button", { name: /^Save to / });
  while (await page.getByText("Unmatched: choose a food").count()) {
    await expect(save).toBeDisabled();
    const card = page.getByRole("listitem").filter({ hasText: "Unmatched: choose a food" }).first();
    await card.getByRole("button", { name: "Search foods" }).click();
    await page.getByRole("searchbox", { name: "Search foods" }).fill("curd");
    await page
      .getByRole("list", { name: "Foods" })
      .getByRole("button", { name: /^Curd \(plain yogurt\)/ })
      .click();
  }

  // Portions are editable; nutrition follows from the database.
  const first = page
    .getByRole("listitem")
    .filter({ has: page.getByLabel("Amount (g)") })
    .first();
  const before = await first.getByText(/kcal$/).first().innerText();
  await first.getByRole("button", { name: /^More / }).click();
  await expect(first.getByText(/kcal$/).first()).not.toHaveText(before);

  await page.getByLabel("Meal").selectOption("breakfast");
  await expect(save).toBeEnabled();
  await save.click();
  await expect(page).toHaveURL(/\/nutrition\?date=/);
  await expect(page.getByText(/Saved \d+ foods to breakfast/)).toBeVisible();
  const breakfast = page.getByRole("region", { name: /Breakfast/ });
  await expect(
    breakfast
      .getByText("Curd (plain yogurt)")
      .or(breakfast.getByText(/Idli|Chapati|Chicken biryani/))
      .first(),
  ).toBeVisible();
});

test("FitCoach answers from the person's own data and handles a crisis message safely", async ({ page }) => {
  await verifiedMember(page, "coach");
  await buyPremium(page);
  await page.goto("/coach");
  await expect(
    page.getByText("General fitness guidance, not medical advice.", { exact: false }),
  ).toBeVisible();
  await noSeriousA11yViolations(page);

  await page.getByRole("button", { name: "Am I on track with my weight?" }).click();
  await expect(page).toHaveURL(/\/coach\?c=/);
  const log = page.getByRole("log", { name: "Messages" });
  await expect(log.getByText("Checked: your weight trend")).toBeVisible({ timeout: 15_000 });
  await expect(log.getByText(/No weigh-ins in this period/)).toBeVisible();
  await expect(page.getByRole("link", { name: "Am I on track with my weight?" })).toBeVisible();

  // Conversations persist.
  await page.reload();
  await expect(
    page.getByRole("log", { name: "Messages" }).getByText(/No weigh-ins in this period/),
  ).toBeVisible();

  await page.getByLabel("Message FitCoach").fill("I make myself throw up after meals");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(log.getByText(/14416/)).toBeVisible();
  await noSeriousA11yViolations(page);

  await page.goto("/dashboard");
  await expect(page.getByRole("heading", { name: "Insights" })).toBeVisible();
});
