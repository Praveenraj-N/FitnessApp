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

async function kcalOf(locator: ReturnType<Page["locator"]>): Promise<number> {
  return Number((await locator.innerText()).replace(/[^\d.]/g, ""));
}

async function searchAndPick(page: Page, query: string, name: string) {
  const box = page.getByRole("searchbox", { name: "Search foods" });
  await box.fill(query);
  await page
    .getByRole("region", { name: "Search results" })
    .getByRole("button", { name: new RegExp(`^${name}`) })
    .first()
    .click();
  await expect(page.getByRole("dialog")).toBeVisible();
}

test("search, log, edit and total a South Indian breakfast", async ({ page }) => {
  await register(page, uniqueEmail("food"));
  await completeOnboarding(page);

  await page.goto("/nutrition/add?meal=breakfast");
  await expect(page.getByText("Foods you log appear here")).toBeVisible();

  // 3 idlis: default portion is "1 piece (38 g)", step up to 3.
  await searchAndPick(page, "idly", "Idli");
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("button", { name: /1 piece \(38 g\)/ })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await dialog.getByRole("button", { name: "More" }).click();
  await dialog.getByRole("button", { name: "More" }).click();
  await expect(dialog.getByLabel("How many")).toHaveValue("2");
  await dialog.getByLabel("How many").fill("3");
  await expect(dialog.getByText("Estimated for 114 g")).toBeVisible();
  await dialog.getByRole("button", { name: "Log to breakfast" }).click();
  await expect(page.getByText("Logged Idli to breakfast")).toBeVisible();

  // Sambar by grams.
  await searchAndPick(page, "sambar", "Sambar");
  await dialog.getByRole("button", { name: "Grams" }).click();
  await dialog.getByLabel("Amount (g)").fill("150");
  await dialog.getByRole("button", { name: "Log to breakfast" }).click();
  await expect(page.getByText("Logged Sambar to breakfast")).toBeVisible();

  await page.goto("/nutrition");
  const breakfast = page.getByRole("region", { name: "Breakfast" });
  await expect(breakfast.getByRole("button", { name: /Idli/ })).toContainText("3 × 1 piece");
  await expect(breakfast.getByRole("button", { name: /Sambar/ })).toContainText("150 g");

  // Meal total equals the sum of its entries.
  const idliKcal = await kcalOf(breakfast.getByRole("button", { name: /Idli/ }).locator(".numeric"));
  const sambarKcal = await kcalOf(breakfast.getByRole("button", { name: /Sambar/ }).locator(".numeric"));
  const mealKcal = await kcalOf(breakfast.locator("header .numeric"));
  expect(Math.abs(mealKcal - (idliKcal + sambarKcal))).toBeLessThanOrEqual(1);

  // Edit: 3 idlis -> 2, then remove sambar.
  await breakfast.getByRole("button", { name: /Idli/ }).click();
  await dialog.getByLabel("How many").fill("2");
  await dialog.getByRole("button", { name: "Save changes" }).click();
  await expect(breakfast.getByRole("button", { name: /Idli/ })).toContainText("2 × 1 piece");
  await breakfast.getByRole("button", { name: /Sambar/ }).click();
  await dialog.getByRole("button", { name: "Remove" }).click();
  await expect(breakfast.getByRole("button", { name: /Sambar/ })).toHaveCount(0);

  await noSeriousA11yViolations(page);

  // The dashboard ring reflects the diary.
  await page.goto("/dashboard");
  await expect(page.getByRole("heading", { name: "Today's meals" })).toBeVisible();
  await expect(page.getByText("Idli", { exact: false }).first()).toBeVisible();
  await expect(page.getByText("1 day food logging streak")).toBeVisible();
});

test("quick add, save a meal, log it again and see trends", async ({ page }) => {
  await register(page, uniqueEmail("meals"));
  await completeOnboarding(page);

  await page.goto("/nutrition/add?meal=lunch");
  await searchAndPick(page, "chawal", "Rice, white, cooked");
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("button", { name: "Log to lunch" }).click();
  await expect(page.getByText("Logged Rice, white, cooked to lunch")).toBeVisible();
  await searchAndPick(page, "dal", "Dal");
  await dialog.getByRole("button", { name: "Log to lunch" }).click();
  await expect(page.getByText("Logged Dal to lunch")).toBeVisible();

  await page.getByRole("button", { name: "Quick add calories" }).click();
  await dialog.getByLabel("What was it? (optional)").fill("Filter coffee at office");
  await dialog.getByLabel("Calories").fill("90");
  await dialog.getByRole("button", { name: "Add calories" }).click();
  await expect(page.getByText("Added 90 kcal to lunch")).toBeVisible();

  await page.goto("/nutrition");
  const lunch = page.getByRole("region", { name: "Lunch" });
  await expect(lunch.getByRole("button", { name: /Filter coffee at office/ })).toContainText("Quick add");
  await lunch.getByRole("button", { name: "Save as meal" }).click();
  await lunch.getByLabel("Meal name").fill("Rice and dal");
  await lunch.getByRole("button", { name: "Save meal" }).click();
  await expect(page.getByText("Saved “Rice and dal”")).toBeVisible();

  await page.goto("/nutrition/meals");
  const card = page.getByRole("listitem").filter({ hasText: "Rice and dal" });
  await card.getByLabel("Log to").selectOption("dinner");
  await card.getByRole("button", { name: "Log today" }).click();
  await expect(page.getByText("Logged “Rice and dal” to dinner")).toBeVisible();

  await page.goto("/nutrition");
  await expect(
    page.getByRole("region", { name: "Dinner" }).getByRole("button", { name: /Dal/ }),
  ).toBeVisible();

  await page.goto("/nutrition/analytics");
  await expect(page.getByText("Days logged")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Daily calories" })).toBeVisible();
  await page.getByText("Show as table").click();
  await expect(page.getByRole("table")).toBeVisible();
  await noSeriousA11yViolations(page);
});

test.describe("on a phone", () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });

  test("a recent food logs again in three taps from the dashboard", async ({ page }) => {
    await register(page, uniqueEmail("taps"));
    await completeOnboarding(page);
    await page.goto("/nutrition/add?meal=snack");
    await searchAndPick(page, "banana", "Banana");
    await page.getByRole("dialog").getByRole("button", { name: "Log to snacks" }).click();
    await expect(page.getByText("Logged Banana to snacks")).toBeVisible();

    await page.goto("/dashboard");
    const before = await kcalOf(page.getByText(/^Eaten$/).locator("xpath=following-sibling::dd[1]"));
    // 1: quick-add button, 2: "Search food", 3: the + beside the recent food.
    await page.getByRole("button", { name: "Add food, workout or weight" }).click();
    await page.getByRole("button", { name: /Search food/ }).click();
    await page.getByRole("button", { name: /Log .*Banana again/ }).click();
    await expect(page.getByText(/Logged Banana to/)).toBeVisible();

    await page.goto("/dashboard");
    const after = await kcalOf(page.getByText(/^Eaten$/).locator("xpath=following-sibling::dd[1]"));
    expect(after).toBeGreaterThan(before);
  });
});
