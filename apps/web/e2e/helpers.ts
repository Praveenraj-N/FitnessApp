import AxeBuilder from "@axe-core/playwright";
import { expect, type Page } from "@playwright/test";

export const PASSWORD = "correct-horse-battery";
const MAILPIT = process.env.MAILPIT_URL ?? "http://localhost:8025";

export function uniqueEmail(tag: string): string {
  return `e2e+${tag}-${Date.now()}-${Math.floor(Math.random() * 1e6)}@example.com`;
}

/** Waits for the newest email to `to` whose subject matches, and returns its token link as a path. */
/** The link in the newest matching email, once at least `atLeast` matching emails have arrived. */
export async function linkFromEmail(to: string, subject: RegExp, atLeast = 1): Promise<string> {
  const deadline = Date.now() + 15_000;
  while (Date.now() < deadline) {
    const res = await fetch(`${MAILPIT}/api/v1/search?query=${encodeURIComponent(`to:"${to}"`)}`);
    const { messages } = (await res.json()) as { messages: { ID: string; Subject: string }[] };
    const matching = messages.filter((m) => subject.test(m.Subject));
    const match = matching.length >= atLeast ? matching[0] : undefined;
    if (match) {
      const message = (await (await fetch(`${MAILPIT}/api/v1/message/${match.ID}`)).json()) as {
        Text: string;
      };
      const link = message.Text.match(/https?:\/\/[^/\s]+(\/\S+token=[\w-]+)/);
      if (link) return link[1];
    }
    await new Promise((r) => setTimeout(r, 500));
  }
  throw new Error(`No email matching ${subject} arrived for ${to}`);
}

export async function register(page: Page, email: string, name = "Asha Kumar") {
  await page.goto("/register");
  await page.getByLabel("Name").fill(name);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByLabel(/I agree to the/).check();
  await page.getByLabel(/I consent/).check();
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/onboarding$/);
}

export async function completeOnboarding(page: Page) {
  await page.getByLabel("Date of birth").fill("1994-06-20");
  // A shown error must clear as soon as the field is fixed, before the user moves on.
  await expect(page.getByText("Enter your date of birth.")).toHaveCount(0);
  await page.getByLabel("Male", { exact: true }).check();
  await page.getByLabel("Height (cm)").fill("175");
  await page.getByLabel("Weight (kg)").fill("72");
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByLabel("Moderately active").check();
  await page.getByLabel("Lose weight").check();
  await page.getByLabel("Diet").selectOption("eggetarian");
  await page.getByRole("button", { name: "See my targets" }).click();
  await expect(page.getByRole("heading", { name: "Suggested daily targets" })).toBeVisible();
  await page.getByRole("button", { name: "Use these targets" }).click();
  await expect(page).toHaveURL(/\/dashboard$/);
}

export async function logOut(page: Page) {
  await page.getByRole("button", { name: "Account menu" }).locator("visible=true").first().click();
  await page.getByRole("menuitem", { name: "Log out" }).click();
  await expect(page).toHaveURL(/\/login$/);
}

/**
 * Fails on serious or critical WCAG 2.1 AA violations. Waits for animations (toasts fading in,
 * sheets sliding) to finish first, so contrast is measured on what people actually see.
 */
export async function noSeriousA11yViolations(page: Page) {
  await page.waitForFunction(() =>
    document
      .getAnimations()
      .every((a) => a.playState !== "running" || a.effect?.getTiming().iterations === Infinity),
  );
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .analyze();
  const serious = results.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  expect(serious.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`)).toEqual([]);
}

/** Registers, onboards and verifies email: the starting point for anything that needs checkout. */
export async function verifiedMember(page: Page, tag: string): Promise<string> {
  const email = uniqueEmail(tag);
  await register(page, email);
  await completeOnboarding(page);
  await page.goto(await linkFromEmail(email, /Verify your email/));
  await expect(page.getByRole("heading", { name: "Email verified" })).toBeVisible();
  return email;
}

/** Buys Premium through the test-mode checkout: signed mock payment, then the signed webhook. */
export async function buyPremium(page: Page, plan = "Premium monthly") {
  await page.goto("/premium");
  await page.getByRole("button", { name: `Get ${plan}` }).click();
  const dialog = page.getByRole("dialog", { name: "Test payment" });
  await dialog.getByRole("button", { name: "Pay (test)" }).click();
  await expect(page.getByText("You have Premium")).toBeVisible({ timeout: 15_000 });
}
