import { describe, expect, it } from "vitest";

import { changePasswordSchema, loginSchema, registerSchema } from "./auth";

const valid = {
  name: "Priya",
  email: "priya@example.com",
  password: "correct-horse-battery",
  acceptTerms: true,
  healthDataConsent: true,
};

function issues(result: { success: boolean; error?: { issues: { path: PropertyKey[] }[] } }) {
  return result.error?.issues.map((i) => i.path.join(".")) ?? [];
}

describe("registerSchema", () => {
  it("accepts a valid registration", () => {
    expect(registerSchema.safeParse(valid).success).toBe(true);
  });

  it("requires a 10+ character password", () => {
    expect(issues(registerSchema.safeParse({ ...valid, password: "short" }))).toContain("password");
  });

  it("rejects the email as password", () => {
    const result = registerSchema.safeParse({ ...valid, password: "Priya@Example.com" });
    expect(issues(result)).toContain("password");
  });

  it("requires both consents", () => {
    const result = registerSchema.safeParse({ ...valid, acceptTerms: false, healthDataConsent: false });
    expect(issues(result)).toEqual(expect.arrayContaining(["acceptTerms", "healthDataConsent"]));
  });

  it("validates and trims email", () => {
    expect(issues(registerSchema.safeParse({ ...valid, email: "not-an-email" }))).toContain("email");
    const parsed = registerSchema.parse({ ...valid, email: "  priya@example.com " });
    expect(parsed.email).toBe("priya@example.com");
  });
});

describe("loginSchema", () => {
  it("requires a password", () => {
    expect(issues(loginSchema.safeParse({ email: "a@b.co", password: "" }))).toContain("password");
  });
});

describe("changePasswordSchema", () => {
  it("rejects reusing the current password", () => {
    const result = changePasswordSchema.safeParse({
      currentPassword: "correct-horse-battery",
      newPassword: "correct-horse-battery",
    });
    expect(issues(result)).toContain("newPassword");
  });
});
