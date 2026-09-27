import { z } from "zod";

import type { Schemas } from "@/lib/api/client";
import { feetInchesToCm, lbToKg, round1, type UnitSystem } from "@/lib/units";

export const MIN_AGE = 18;

export const sexOptions = [
  { value: "male", label: "Male" },
  { value: "female", label: "Female" },
  { value: "unspecified", label: "Prefer not to say" },
] as const;

export const activityOptions = [
  { value: "sedentary", label: "Mostly sitting", hint: "Desk job, little exercise" },
  { value: "light", label: "Lightly active", hint: "Exercise 1–3 days a week" },
  { value: "moderate", label: "Moderately active", hint: "Exercise 3–5 days a week" },
  { value: "very_active", label: "Very active", hint: "Hard training 6–7 days a week" },
  { value: "extra_active", label: "Extremely active", hint: "Physical job plus training" },
] as const;

export const goalOptions = [
  { value: "weight_loss", label: "Lose weight", hint: "A moderate calorie deficit" },
  { value: "maintenance", label: "Maintain weight", hint: "Eat about what you burn" },
  { value: "muscle_gain", label: "Build muscle", hint: "A small calorie surplus" },
  { value: "general_fitness", label: "Get fitter", hint: "Balanced targets, no deficit" },
] as const;

export const dietOptions = [
  { value: "vegetarian", label: "Vegetarian" },
  { value: "eggetarian", label: "Eggetarian" },
  { value: "non_vegetarian", label: "Non-vegetarian" },
  { value: "vegan", label: "Vegan" },
  { value: "custom", label: "Something else" },
] as const;

type Values<T extends readonly { value: string }[]> = T[number]["value"];

function ageOn(dob: Date, today: Date): number {
  const beforeBirthday =
    today.getMonth() < dob.getMonth() ||
    (today.getMonth() === dob.getMonth() && today.getDate() < dob.getDate());
  return today.getFullYear() - dob.getFullYear() - (beforeBirthday ? 1 : 0);
}

const optionalNumber = z.preprocess(
  (v) => (v === "" || v === null || (typeof v === "number" && Number.isNaN(v)) ? undefined : v),
  z.coerce.number().optional(),
);

/**
 * Form values are in the user's chosen units; `toProfilePayload` converts to the API's metric.
 */
export const profileSchema = z
  .object({
    dateOfBirth: z.string().min(1, "Enter your date of birth."),
    sex: z.enum(["male", "female", "unspecified"], { error: "Choose an option." }),
    unitSystem: z.enum(["metric", "imperial"]),
    heightCm: optionalNumber,
    heightFeet: optionalNumber,
    heightInches: optionalNumber,
    weight: z.coerce.number({ error: "Enter your weight." }).positive("Enter your weight."),
    activityLevel: z.enum(activityOptions.map((o) => o.value) as [Values<typeof activityOptions>], {
      error: "Choose your activity level.",
    }),
    fitnessGoal: z.enum(goalOptions.map((o) => o.value) as [Values<typeof goalOptions>], {
      error: "Choose a goal.",
    }),
    dietPreference: z.enum(dietOptions.map((o) => o.value) as [Values<typeof dietOptions>], {
      error: "Choose a diet preference.",
    }),
    workoutDaysPerWeek: z.coerce.number().int().min(0).max(7),
    allergies: z.string().max(500),
    timezone: z.string().min(1),
  })
  .superRefine((v, ctx) => {
    const dob = new Date(`${v.dateOfBirth}T00:00:00`);
    if (Number.isNaN(dob.getTime())) {
      ctx.addIssue({ code: "custom", path: ["dateOfBirth"], message: "Enter a valid date." });
    } else {
      const age = ageOn(dob, new Date());
      if (age < MIN_AGE) {
        ctx.addIssue({
          code: "custom",
          path: ["dateOfBirth"],
          message: `You must be at least ${MIN_AGE} to use FitTrack AI.`,
        });
      } else if (age > 100) {
        ctx.addIssue({ code: "custom", path: ["dateOfBirth"], message: "Check the year." });
      }
    }

    const heightCm = heightInCm(v);
    if (heightCm === null) {
      const path = v.unitSystem === "metric" ? ["heightCm"] : ["heightFeet"];
      ctx.addIssue({ code: "custom", path, message: "Enter your height." });
    } else if (heightCm < 50 || heightCm > 280) {
      const path = v.unitSystem === "metric" ? ["heightCm"] : ["heightFeet"];
      ctx.addIssue({ code: "custom", path, message: "Check your height." });
    }

    const kg = v.unitSystem === "metric" ? v.weight : lbToKg(v.weight);
    if (kg < 20 || kg > 500) {
      ctx.addIssue({ code: "custom", path: ["weight"], message: "Check your weight." });
    }
  });

export type ProfileFormInput = z.input<typeof profileSchema>;
export type ProfileFormValues = z.output<typeof profileSchema>;

function heightInCm(v: {
  unitSystem: UnitSystem;
  heightCm?: number;
  heightFeet?: number;
  heightInches?: number;
}): number | null {
  if (v.unitSystem === "metric") return v.heightCm ?? null;
  if (v.heightFeet === undefined) return null;
  return feetInchesToCm(v.heightFeet, v.heightInches ?? 0);
}

export function parseAllergies(text: string): string[] {
  return [
    ...new Set(
      text
        .split(",")
        .map((a) => a.trim())
        .filter(Boolean)
        .map((a) => a.slice(0, 50)),
    ),
  ].slice(0, 30);
}

export function toProfilePayload(v: ProfileFormValues): Schemas["ProfileIn"] {
  const heightCm = heightInCm(v) ?? 0;
  const weightKg = v.unitSystem === "metric" ? v.weight : lbToKg(v.weight);
  return {
    date_of_birth: v.dateOfBirth,
    sex_for_calculation: v.sex,
    height_cm: round1(heightCm),
    weight_kg: round1(weightKg),
    activity_level: v.activityLevel,
    fitness_goal: v.fitnessGoal,
    diet_preference: v.dietPreference,
    allergies: parseAllergies(v.allergies),
    unit_system: v.unitSystem,
    workout_days_per_week: v.workoutDaysPerWeek,
    timezone: v.timezone,
  };
}

export const manualTargetsSchema = z.object({
  calories: z.coerce
    .number({ error: "Enter a calorie target." })
    .int("Use a whole number.")
    .min(1000, "Targets below 1,000 kcal aren't supported.")
    .max(10000, "Check this number."),
  protein: z.coerce.number().min(0).max(1000),
  carbs: z.coerce.number().min(0).max(2000),
  fat: z.coerce.number().min(0).max(1000),
});
export type ManualTargetsInput = z.input<typeof manualTargetsSchema>;
export type ManualTargetsValues = z.output<typeof manualTargetsSchema>;
