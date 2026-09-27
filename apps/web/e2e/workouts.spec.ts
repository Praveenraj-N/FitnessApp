import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { completeOnboarding, register, uniqueEmail } from "./helpers";

async function noSeriousA11yViolations(page: Page) {
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .analyze();
  const serious = results.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  expect(serious.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`)).toEqual([]);
}

async function startEmptyWorkoutWith(page: Page, exercise: string) {
  await page.goto("/workouts/today");
  await page.getByRole("button", { name: "Start an empty workout" }).click();
  await expect(page).toHaveURL(/\/workouts\/session\//);
  await page.getByRole("button", { name: "Add exercise" }).click();
  await page.getByRole("searchbox", { name: "Search exercises" }).fill(exercise);
  await page
    .getByRole("list", { name: "Exercises" })
    .getByRole("button", { name: new RegExp(`^${exercise}`) })
    .first()
    .click();
  await expect(page.getByRole("heading", { name: exercise, level: 2 })).toBeVisible();
}

async function logSet(page: Page, n: number, kg: string, reps: string) {
  await page.getByLabel(`Set ${n} kg`).fill(kg);
  await page.getByLabel(`Set ${n} Reps`).fill(reps);
  await page.getByRole("button", { name: `Complete set ${n}` }).click();
  await expect(page.getByRole("button", { name: `Undo set ${n}` })).toBeVisible();
}

test("log a leg day, see volume, then beat a record next time", async ({ page }) => {
  await register(page, uniqueEmail("lift"));
  await completeOnboarding(page);

  await startEmptyWorkoutWith(page, "Leg press");
  // A weighted set needs its weight before it can be ticked.
  await page.getByLabel("Set 1 kg").fill("");
  await page.getByRole("button", { name: "Complete set 1" }).click();
  await expect(page.getByText("Enter the weight for this set (0 for bodyweight).")).toBeVisible();
  await expect(page.getByLabel("Set 1 kg")).toBeFocused();
  await logSet(page, 1, "50", "15");
  await expect(page.getByRole("timer")).toBeVisible(); // rest timer starts after a set
  await page.getByRole("button", { name: "Skip" }).click();
  await page.getByRole("button", { name: "Add set" }).click();
  await expect(page.getByLabel("Set 2 kg")).toHaveValue("50"); // copies the last set
  await logSet(page, 2, "50", "15");
  await page.getByRole("button", { name: "Add set" }).click();
  await logSet(page, 3, "55", "10");
  await noSeriousA11yViolations(page);

  await page.getByRole("button", { name: "Finish" }).click();
  const summary = page.getByRole("region", { name: "Workout done" });
  await expect(summary).toContainText("2,050 kg"); // 50x15 + 50x15 + 55x10
  await expect(summary).toContainText("Achievement unlocked: First workout");

  // Next time: last time's sets are shown, the row is pre-filled, and beating a best is flagged.
  await startEmptyWorkoutWith(page, "Leg press");
  await expect(page.getByText(/Last time .*50 × 15, 50 × 15, 55 × 10/)).toBeVisible();
  await expect(page.getByText(/Suggested progression: repeat 55 kg/)).toBeVisible();
  await expect(page.getByLabel("Set 1 kg")).toHaveValue("55");
  await logSet(page, 1, "55", "15");
  await expect(page.getByText("PR", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Finish" }).click();
  await expect(page.getByText("New personal record: Leg press").first()).toBeVisible();

  await page.goto("/workouts/history");
  await expect(page.locator("main a[href^='/workouts/session/']")).toHaveCount(2);
  await page.goto("/workouts/records");
  await expect(page.getByRole("link", { name: "Leg press" })).toBeVisible();
  await noSeriousA11yViolations(page);
  await page.goto("/workouts/exercises/leg-press");
  // 55x15 is past the 12-rep limit for a 1RM estimate, so only one point exists: no trend chart yet.
  await expect(page.getByRole("heading", { name: "Your records" })).toBeVisible();
  await expect(page.getByText("55 kg × 15").first()).toBeVisible();
});

test("choose a template plan and see it in today's workout", async ({ page }) => {
  await register(page, uniqueEmail("plan"));
  await completeOnboarding(page);
  await page.goto("/workouts/plans");
  const template = page.getByRole("listitem").filter({ hasText: "Upper/lower, 4 days" });
  await template.getByRole("button", { name: "Use this plan" }).click();
  await expect(page).toHaveURL(/\/workouts\/plans\/[\w-]+$/);
  await expect(page.getByText("Active plan", { exact: true })).toBeVisible();
  await expect(page.getByRole("region", { name: "Monday" }).getByText("Barbell bench press")).toBeVisible();

  await page.goto("/workouts/today");
  await expect(page.getByText(/in Upper\/lower, 4 days/)).toBeVisible();
  // Either today's planned day or, on a rest day, buttons for each training day.
  const start = page.getByRole("button", { name: /^(Start (Upper|Lower) [AB]|Upper A)$/ }).first();
  await start.click();
  await expect(page).toHaveURL(/\/workouts\/session\//);
  await expect(page.getByRole("heading", { level: 2 }).first()).toBeVisible();
  await noSeriousA11yViolations(page);
});

test("a set logged without connection saves when the connection returns", async ({ page, context }) => {
  await register(page, uniqueEmail("offline"));
  await completeOnboarding(page);
  await startEmptyWorkoutWith(page, "Goblet squat");

  await context.setOffline(true);
  await page.getByLabel("Set 1 kg").fill("16");
  await page.getByLabel("Set 1 Reps").fill("12");
  await page.getByRole("button", { name: "Complete set 1" }).click();
  await expect(page.getByLabel("Not saved yet, retrying")).toBeVisible();

  await context.setOffline(false);
  await expect(page.getByLabel("Not saved yet, retrying")).toHaveCount(0, { timeout: 15_000 });
  await page.reload();
  await expect(page.getByRole("button", { name: "Undo set 1" })).toBeVisible();
  await expect(page.getByLabel("Set 1 kg")).toHaveValue("16");
});
