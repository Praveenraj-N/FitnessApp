import { expect, test } from "@playwright/test";

import { noSeriousA11yViolations, verifiedMember } from "./helpers";

test("choose reminder settings and open the notification bell", async ({ page }) => {
  await verifiedMember(page, "notify");

  await page.goto("/settings/notifications");
  await expect(page.getByRole("heading", { name: "Settings" })).toBeVisible();
  await noSeriousA11yViolations(page);

  await page.getByLabel("Meal reminder time").fill("13:30");
  await page.getByRole("group", { name: "Reminders" }).getByLabel("By email").first().check();
  await page.getByLabel("Show achievements").uncheck();
  await page.getByRole("button", { name: "Save notification settings" }).click();
  await expect(page.getByText("Notification settings saved")).toBeVisible();

  await page.reload();
  await expect(page.getByLabel("Meal reminder time")).toHaveValue("13:30");
  await expect(page.getByLabel("Show achievements")).not.toBeChecked();

  await page
    .getByRole("button", { name: /^Notifications/ })
    .first()
    .click();
  await expect(page.getByRole("menu")).toContainText("Nothing yet");
  await page.getByRole("menuitem", { name: "Notification settings" }).click();
  await expect(page).toHaveURL(/\/settings\/notifications/);
});
