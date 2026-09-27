// Dev helper: walks the main flows and saves screenshots for design review.
// Usage: node scripts/screenshots.mjs <outDir>   (web on :3000, API on :8000 must be running)
import { mkdirSync } from "node:fs";
import { join } from "node:path";
import { chromium } from "@playwright/test";

const out = process.argv[2] ?? "screenshots";
mkdirSync(out, { recursive: true });
const BASE = process.env.BASE_URL ?? "http://localhost:3000";
const email = `shots+${Date.now()}@example.com`;

const browser = await chromium.launch();
const shot = (page, name) => page.screenshot({ path: join(out, `${name}.png`), fullPage: true });

for (const [label, viewport] of [
  ["desktop", { width: 1366, height: 860 }],
  ["mobile", { width: 390, height: 844 }],
]) {
  const context = await browser.newContext({ viewport, reducedMotion: "reduce" });
  const page = await context.newPage();
  await page.goto(`${BASE}/`);
  await shot(page, `${label}-landing`);
  await page.goto(`${BASE}/login`);
  await shot(page, `${label}-login`);
  await context.close();
}

// Full journey on mobile: register -> onboarding -> dashboard.
const context = await browser.newContext({ viewport: { width: 390, height: 844 }, reducedMotion: "reduce" });
const page = await context.newPage();
await page.goto(`${BASE}/register`);
await page.getByLabel("Name").fill("Priya Raman");
await page.getByLabel("Email").fill(email);
await page.getByLabel("Password", { exact: true }).fill("correct-horse-battery");
await page.getByLabel(/I agree to the/).check();
await page.getByLabel(/I consent/).check();
await shot(page, "mobile-register");
await page.getByRole("button", { name: "Create account" }).click();
await page.waitForURL("**/onboarding");
await page.getByLabel("Date of birth").fill("1996-01-15");
await page.getByLabel("Female").check();
await page.getByLabel("Height (cm)").fill("162");
await page.getByLabel("Weight (kg)").fill("58");
await shot(page, "mobile-onboarding-1");
await page.getByRole("button", { name: "Continue" }).click();
await page.getByLabel("Moderately active").check();
await page.getByLabel("Build muscle").check();
await page.getByLabel("Diet").selectOption("vegetarian");
await shot(page, "mobile-onboarding-2");
await page.getByRole("button", { name: "See my targets" }).click();
await page.getByRole("heading", { name: "Suggested daily targets" }).waitFor();
await shot(page, "mobile-onboarding-3");
await page.getByRole("button", { name: "Use these targets" }).click();
await page.waitForURL("**/dashboard");
await page.getByRole("heading", { name: /Today's meals/ }).waitFor();
await shot(page, "mobile-dashboard");
await page.getByRole("button", { name: "Add food, workout or weight" }).click();
await page.getByRole("heading", { name: "Add to today" }).waitFor();
await page.screenshot({ path: join(out, "mobile-quick-add.png") });
await page.keyboard.press("Escape");

await page.setViewportSize({ width: 1366, height: 860 });
await page.goto(`${BASE}/dashboard`);
await page.getByRole("heading", { name: /Today's meals/ }).waitFor();
await shot(page, "desktop-dashboard");
await page.goto(`${BASE}/settings/account`);
await page.getByRole("heading", { name: "Signed-in devices" }).waitFor();
await shot(page, "desktop-settings-account");
await page.goto(`${BASE}/tools/tdee`);
await shot(page, "desktop-tools-tdee");

await page.emulateMedia({ colorScheme: "dark" });
await page.goto(`${BASE}/dashboard`);
await page.getByRole("heading", { name: /Today's meals/ }).waitFor();
await shot(page, "desktop-dashboard-dark");

await browser.close();
console.log(`Saved screenshots for ${email} to ${out}`);
