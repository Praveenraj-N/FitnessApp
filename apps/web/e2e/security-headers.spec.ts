import { expect, test } from "@playwright/test";

test("pages send a nonce-based CSP and nothing on the page violates it", async ({ page }) => {
  const violations: string[] = [];
  page.on("console", (message) => {
    if (/Content Security Policy/i.test(message.text())) violations.push(message.text());
  });

  const first = await page.goto("/");
  const second = await page.request.get("/");
  const policy = first?.headers()["content-security-policy"] ?? "";
  expect(policy).toMatch(/script-src 'self' 'nonce-[A-Za-z0-9+/=]+' 'strict-dynamic'/);
  expect(policy).toContain("frame-ancestors 'none'");
  expect(policy).toContain("object-src 'none'");
  // A new nonce on every response.
  expect(second.headers()["content-security-policy"]).not.toEqual(policy);
  expect(first?.headers()["x-content-type-options"]).toBe("nosniff");

  await page.goto("/login");
  await page.goto("/tools/tdee");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  expect(violations).toEqual([]);
});
