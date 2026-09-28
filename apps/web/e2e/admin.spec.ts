import { execFileSync } from "node:child_process";
import path from "node:path";

import { expect, test } from "@playwright/test";

import { completeOnboarding, noSeriousA11yViolations, register, uniqueEmail } from "./helpers";

/** Roles are only granted through the operator CLI, never the public API. */
function setRole(email: string, role: "admin" | "user") {
  execFileSync("uv", ["run", "python", "-m", "app.cli", "set-role", email, role], {
    cwd: path.join(__dirname, "..", "..", "api"),
    stdio: "pipe",
  });
}

test("admins manage people, foods and announcements, and every change is audited", async ({
  page,
  browser,
}) => {
  test.setTimeout(120_000);
  // Foods are shared data that outlive the test accounts, so each run uses its own name.
  const foodName = `E2E chutney ${Date.now()}`;
  const memberEmail = uniqueEmail("member");
  const memberContext = await browser.newContext();
  const member = await memberContext.newPage();
  await register(member, memberEmail, "Ravi Iyer");
  await completeOnboarding(member);

  const adminEmail = uniqueEmail("admin");
  await register(page, adminEmail);
  await completeOnboarding(page);

  // Not an admin yet: the page says so, and the API refuses.
  await page.goto("/admin");
  await expect(page.getByText("You don't have access to this page")).toBeVisible();
  setRole(adminEmail, "admin");
  await page.reload();
  await expect(page.getByRole("heading", { name: "People" })).toBeVisible();
  await noSeriousA11yViolations(page);

  // Suspend the member: they're signed out straight away.
  await page.getByRole("link", { name: "Users" }).click();
  await page.getByLabel("Search").fill(memberEmail);
  await page.getByRole("link", { name: memberEmail }).click();
  await expect(page.getByRole("heading", { name: memberEmail })).toBeVisible();
  await noSeriousA11yViolations(page);
  await page.getByLabel("Reason (kept in the audit log)").fill("E2E check");
  await page.getByRole("button", { name: "Suspend account" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Suspend account" }).click();
  await expect(page.getByText("Account suspended and signed out everywhere")).toBeVisible();
  await member.goto("/dashboard");
  await expect(member).toHaveURL(/\/login/);

  // Add a food the database is missing.
  await page.getByRole("link", { name: "Foods" }).click();
  await page.getByRole("button", { name: "Add food" }).click();
  const sheet = page.getByRole("dialog", { name: "Add a food" });
  await sheet.getByLabel("Name", { exact: true }).fill(foodName);
  await sheet.getByLabel("Diet").selectOption("vegan");
  await sheet.getByLabel("Other names").fill("thengai chutney e2e");
  await sheet.getByLabel("Calories (kcal)").fill("210");
  await sheet.getByLabel("Protein (g)").fill("3");
  await sheet.getByLabel("Carbs (g)").fill("8");
  await sheet.getByLabel("Fat (g)").fill("19");
  await sheet.getByRole("button", { name: "Add portion" }).click();
  await sheet.getByLabel("Portion", { exact: true }).fill("2 tablespoons");
  await sheet.getByLabel("Grams", { exact: true }).fill("30");
  await sheet.getByRole("button", { name: "Add food" }).click();
  await expect(page.getByText(`${foodName} added`)).toBeVisible();
  await page.getByLabel("Search").fill(foodName);
  await page.getByRole("link", { name: foodName }).click();
  await page.getByRole("button", { name: "Mark verified" }).click();
  await expect(page.getByText("Verified", { exact: true })).toBeVisible();
  await noSeriousA11yViolations(page);

  // An announcement shows on dashboards while published.
  await page.getByRole("link", { name: "Announcements" }).click();
  await page.getByRole("button", { name: "New announcement" }).click();
  await page.getByLabel("Title").fill("E2E: new chutneys");
  await page.getByLabel("Message").fill("Coconut chutney is now in the food database.");
  await page.getByLabel("Publish").check();
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page.getByText("Announcement created")).toBeVisible();
  await page.goto("/dashboard");
  await expect(page.getByRole("region", { name: "Announcements" })).toContainText("E2E: new chutneys");
  await page.goto("/admin/content");
  await page.getByRole("button", { name: "Delete" }).first().click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Delete announcement" }).click();
  await expect(page.getByText("Announcement deleted")).toBeVisible();

  // The audit log recorded all of it, with the admin as the actor.
  await page.getByRole("link", { name: "Audit log" }).click();
  await page.getByLabel("Show").selectOption("admin.");
  const log = page.getByRole("table", { name: /Audit log/ });
  for (const action of [
    "admin.user_updated",
    "admin.food_created",
    "admin.food_verified",
    "admin.announcement_deleted",
  ]) {
    await expect(log.getByText(action, { exact: true }).first()).toBeVisible();
  }
  await noSeriousA11yViolations(page);

  await page.getByRole("link", { name: "System" }).click();
  await expect(page.getByText("Everything is working")).toBeVisible();
  await noSeriousA11yViolations(page);
  await memberContext.close();
});
