import { describe, expect, it } from "vitest";

import { parseAllergies, profileSchema, toProfilePayload, type ProfileFormInput } from "./profile";

function yearsAgo(years: number): string {
  const d = new Date();
  d.setFullYear(d.getFullYear() - years);
  return d.toISOString().slice(0, 10);
}

const base: ProfileFormInput = {
  dateOfBirth: "1996-01-15",
  sex: "female",
  unitSystem: "metric",
  heightCm: "162",
  heightFeet: "",
  heightInches: "",
  weight: "58",
  activityLevel: "moderate",
  fitnessGoal: "muscle_gain",
  dietPreference: "vegetarian",
  workoutDaysPerWeek: "4",
  allergies: "Peanuts, shellfish, , peanuts",
  timezone: "Asia/Kolkata",
};

function errorPaths(input: ProfileFormInput): string[] {
  const result = profileSchema.safeParse(input);
  return result.success ? [] : result.error.issues.map((i) => i.path.join("."));
}

describe("profileSchema", () => {
  it("builds a metric payload", () => {
    const payload = toProfilePayload(profileSchema.parse(base));
    expect(payload).toMatchObject({
      date_of_birth: "1996-01-15",
      sex_for_calculation: "female",
      height_cm: 162,
      weight_kg: 58,
      workout_days_per_week: 4,
      allergies: ["Peanuts", "shellfish", "peanuts"],
      unit_system: "metric",
    });
  });

  it("converts imperial input to metric for the API", () => {
    const payload = toProfilePayload(
      profileSchema.parse({
        ...base,
        unitSystem: "imperial",
        heightCm: "",
        heightFeet: "5",
        heightInches: "4",
        weight: "128",
      }),
    );
    expect(payload.height_cm).toBe(162.6);
    expect(payload.weight_kg).toBe(58.1);
    expect(payload.unit_system).toBe("imperial");
  });

  it("requires adults", () => {
    expect(errorPaths({ ...base, dateOfBirth: yearsAgo(17) })).toContain("dateOfBirth");
    expect(errorPaths({ ...base, dateOfBirth: yearsAgo(19) })).toEqual([]);
  });

  it("rejects missing and out-of-range body measurements", () => {
    expect(errorPaths({ ...base, heightCm: "" })).toContain("heightCm");
    expect(errorPaths({ ...base, heightCm: "20" })).toContain("heightCm");
    expect(errorPaths({ ...base, weight: "" })).toContain("weight");
    expect(errorPaths({ ...base, unitSystem: "imperial", weight: "30" })).toContain("weight");
  });

  it("requires the choice fields", () => {
    const paths = errorPaths({ ...base, dietPreference: "" as never, sex: undefined as never });
    expect(paths).toEqual(expect.arrayContaining(["dietPreference", "sex"]));
  });
});

describe("parseAllergies", () => {
  it("trims, drops blanks and de-duplicates exact repeats", () => {
    expect(parseAllergies(" a, b ,, a ")).toEqual(["a", "b"]);
  });
});
