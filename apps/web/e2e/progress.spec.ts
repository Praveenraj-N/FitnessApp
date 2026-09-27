import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import path from "node:path";

import { completeOnboarding, register, uniqueEmail } from "./helpers";

const PHOTO = path.join(__dirname, "fixtures", "progress-front.jpg");

async function noSeriousA11yViolations(page: Page) {
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .analyze();
  const serious = results.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  expect(serious.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`)).toEqual([]);
}

function isoDaysAgo(days: number): string {
  const d = new Date(new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" }).format(new Date()));
  d.setUTCDate(d.getUTCDate() - days);
  return d.toISOString().slice(0, 10);
}

test("log weigh-ins and measurements, see the trend", async ({ page }) => {
  await register(page, uniqueEmail("weight"));
  await completeOnboarding(page);

  await page.goto("/progress/weight");
  await expect(page.getByText(/No weigh-ins in the last/)).toBeVisible();
  await page.getByLabel("Weight (kg)").fill("5");
  await page.getByRole("button", { name: "Save weight" }).click();
  await expect(page.getByText("Enter a value between 20 kg and 500 kg.")).toBeVisible();

  await page.getByLabel("Date").fill(isoDaysAgo(8));
  await page.getByLabel("Weight (kg)").fill("73.4");
  await page.getByRole("button", { name: "Save weight" }).click();
  await expect(page.getByText(/Logged 73.4 kg/)).toBeVisible();
  await page.getByLabel("Date").fill(isoDaysAgo(0));
  await page.getByLabel("Weight (kg)").fill("72.5");
  await page.getByRole("button", { name: "Save weight" }).click();

  const recent = page.getByRole("region", { name: "Recent weigh-ins" });
  await expect(recent.getByRole("listitem")).toHaveCount(2);
  await expect(page.getByText("Trend weight")).toBeVisible();
  await expect(page.getByText("A week, over the last 4 weeks")).toBeVisible();
  await expect(page.getByText(/^−\d+(\.\d)? kg$/).first()).toBeVisible(); // losing, as logged
  await page.getByText("Show as table").click();
  await expect(page.getByRole("table", { name: "Weigh-ins and 7-day trend" })).toContainText("72.5");
  await noSeriousA11yViolations(page);

  // The newest weigh-in becomes the profile weight on the dashboard.
  await page.goto("/dashboard");
  await expect(page.getByRole("region", { name: "Body" })).toContainText("72.5 kg");

  await page.goto("/progress/measurements");
  await page.getByLabel("Waist (cm)").fill("86");
  await page.getByRole("button", { name: "Save check-in" }).click();
  await expect(page.getByText(/Saved measurements for today/)).toBeVisible();
  const history = page.getByRole("table", { name: /Measurement history/ });
  await expect(history).toContainText("86 cm");
  await expect(page.getByRole("heading", { name: "Update check-in" })).toBeVisible();
  await expect(page.getByLabel("Weight (kg)")).toHaveValue("72.5"); // today's entry, pre-filled
  await noSeriousA11yViolations(page);

  await history.getByRole("button", { name: "Delete check-in for Today" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Delete check-in" }).click();
  await expect(page.getByText("No measurements yet")).toBeVisible();

  await page.goto("/progress/analytics");
  await expect(page.getByRole("heading", { name: "Body" })).toBeVisible();
  await expect(page.getByText("No workouts in this period")).toBeVisible();
  await noSeriousA11yViolations(page);
});

test("progress photos stay private and can be compared, downloaded and deleted", async ({
  page,
  browser,
}) => {
  await register(page, uniqueEmail("photos"));
  await completeOnboarding(page);
  await page.goto("/progress/photos");
  await expect(page.getByText("Only you can see these.")).toBeVisible();

  // Content is checked on the server, not the file name.
  await page.getByLabel("Photo", { exact: true }).setInputFiles({
    name: "not-a-photo.jpg",
    mimeType: "image/jpeg",
    buffer: Buffer.from("<svg onload=alert(1)>"),
  });
  await page.getByRole("button", { name: "Upload photo" }).click();
  await expect(page.getByText("Upload a JPEG, PNG, WebP or HEIC photo.")).toBeVisible();

  for (const [daysAgo, pose] of [
    [30, "Front"],
    [0, "Front"],
  ] as const) {
    await page.getByLabel("Photo", { exact: true }).setInputFiles(PHOTO);
    await page.getByLabel(pose, { exact: true }).check();
    await page.getByLabel("Date taken").fill(isoDaysAgo(daysAgo));
    await page.getByRole("button", { name: "Upload photo" }).click();
    await expect(page.getByText(`${pose} photo saved`).last()).toBeVisible();
  }

  const compare = page.getByRole("region", { name: "Compare" });
  await expect(compare.getByRole("img")).toHaveCount(2);
  const loaded = await compare
    .getByRole("img")
    .first()
    .evaluate((img: HTMLImageElement) => img.decode().then(() => img.naturalWidth));
  expect(loaded).toBeGreaterThan(0);
  await noSeriousA11yViolations(page);

  // The image URL is useless to anyone else.
  const src = await compare.getByRole("img").first().getAttribute("src");
  const stranger = await browser.newContext();
  const response = await stranger.request.get(new URL(src!, page.url()).toString());
  expect(response.status()).toBe(401);
  await stranger.close();

  await page
    .getByRole("button", { name: /^View front photo from/ })
    .first()
    .click();
  const viewer = page.getByRole("dialog");
  const download = page.waitForEvent("download");
  await viewer.getByRole("link", { name: "Download" }).click();
  expect((await download).suggestedFilename()).toMatch(/^fittrack-\d{4}-\d{2}-\d{2}-front\.jpg$/);

  await viewer.getByRole("button", { name: "Delete" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Delete photo" }).click();
  await expect(page.getByText("Photo deleted")).toBeVisible();
  await expect(page.getByRole("button", { name: /^View front photo from/ })).toHaveCount(1);
});

test("download all my data", async ({ page }) => {
  await register(page, uniqueEmail("export"));
  await completeOnboarding(page);
  await page.goto("/settings/data");
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download my data" }).click();
  expect((await download).suggestedFilename()).toMatch(/^fittrack-export-.*\.zip$/);
  await noSeriousA11yViolations(page);
});
