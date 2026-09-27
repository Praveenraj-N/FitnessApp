import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { completeOnboarding, register, uniqueEmail } from "./helpers";

async function expectNoSeriousViolations(page: Page) {
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .analyze();
  const serious = results.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  expect(
    serious.map((v) => `${v.id}: ${v.help} (${v.nodes.map((n) => n.target.join(" ")).join(", ")})`),
  ).toEqual([]);
}

const PUBLIC_PAGES = [
  "/",
  "/features",
  "/pricing",
  "/about",
  "/privacy",
  "/login",
  "/register",
  "/forgot-password",
  "/tools/tdee",
];

for (const path of PUBLIC_PAGES) {
  test(`${path} has no serious accessibility violations`, async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto(path);
    await expectNoSeriousViolations(page);
  });
}

test("app pages have no serious accessibility violations, light and dark", async ({ page }) => {
  await register(page, uniqueEmail("a11y"));
  await expectNoSeriousViolations(page);
  await completeOnboarding(page);
  for (const path of [
    "/dashboard",
    "/settings/profile",
    "/settings/goals",
    "/settings/account",
    "/nutrition",
  ]) {
    await page.goto(path);
    await page.getByRole("heading", { level: 1 }).first().waitFor();
    await page.waitForLoadState("networkidle");
    await expectNoSeriousViolations(page);
  }
  await page.emulateMedia({ colorScheme: "dark" });
  await page.goto("/dashboard");
  await page.getByRole("heading", { name: /Today.s meals/ }).waitFor();
  await expectNoSeriousViolations(page);
});
