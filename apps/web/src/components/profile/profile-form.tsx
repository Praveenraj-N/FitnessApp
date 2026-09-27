"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMemo, useState } from "react";
import { Controller, useForm, useWatch, type Path } from "react-hook-form";

import {
  ChoiceCards,
  Field,
  fieldAria,
  FormAlert,
  NativeSelect,
  SubmitButton,
} from "@/components/forms/field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { Schemas } from "@/lib/api/client";
import { applyApiErrors } from "@/lib/forms";
import { cmToFeetInches, feetInchesToCm, kgToLb, lbToKg, round1 } from "@/lib/units";
import {
  activityOptions,
  dietOptions,
  goalOptions,
  profileSchema,
  sexOptions,
  toProfilePayload,
  type ProfileFormInput,
  type ProfileFormValues,
} from "@/lib/validation/profile";

const STEP_FIELDS: Path<ProfileFormInput>[][] = [
  ["dateOfBirth", "sex", "unitSystem", "heightCm", "heightFeet", "heightInches", "weight"],
  ["activityLevel", "fitnessGoal", "dietPreference", "workoutDaysPerWeek", "allergies", "timezone"],
];

// API field names → form fields, for server-side validation errors.
const API_FIELDS: Record<string, Path<ProfileFormInput>> = {
  date_of_birth: "dateOfBirth",
  sex_for_calculation: "sex",
  height_cm: "heightCm",
  weight_kg: "weight",
  activity_level: "activityLevel",
  fitness_goal: "fitnessGoal",
  diet_preference: "dietPreference",
  workout_days_per_week: "workoutDaysPerWeek",
  timezone: "timezone",
};

function detectTimezone(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || "Asia/Kolkata";
  } catch {
    return "Asia/Kolkata";
  }
}

function toFormValues(profile: Schemas["ProfileOut"] | null | undefined): ProfileFormInput {
  if (!profile) {
    return {
      dateOfBirth: "",
      sex: undefined as unknown as "male",
      unitSystem: "metric",
      heightCm: "",
      heightFeet: "",
      heightInches: "",
      weight: "",
      activityLevel: undefined as unknown as "moderate",
      fitnessGoal: undefined as unknown as "maintenance",
      dietPreference: "" as unknown as "vegetarian",
      workoutDaysPerWeek: 3,
      allergies: "",
      timezone: detectTimezone(),
    };
  }
  const cm = Number(profile.height_cm);
  const kg = Number(profile.weight_kg);
  const { feet, inches } = cmToFeetInches(cm);
  const imperial = profile.unit_system === "imperial";
  return {
    dateOfBirth: profile.date_of_birth,
    sex: profile.sex_for_calculation,
    unitSystem: profile.unit_system,
    heightCm: String(Math.round(cm)),
    heightFeet: String(feet),
    heightInches: String(inches),
    weight: String(imperial ? Math.round(kgToLb(kg)) : kg),
    activityLevel: profile.activity_level,
    fitnessGoal: profile.fitness_goal,
    dietPreference: profile.diet_preference,
    workoutDaysPerWeek: profile.workout_days_per_week,
    allergies: profile.allergies.join(", "),
    timezone: profile.timezone,
  };
}

interface ProfileFormProps {
  profile?: Schemas["ProfileOut"] | null;
  /** Onboarding shows the form in two steps; settings shows everything. */
  stepped?: boolean;
  submitLabel: string;
  pendingLabel: string;
  onSubmit: (payload: Schemas["ProfileIn"]) => Promise<void>;
}

export function ProfileForm({
  profile,
  stepped = false,
  submitLabel,
  pendingLabel,
  onSubmit,
}: ProfileFormProps) {
  const defaultValues = useMemo(() => toFormValues(profile), [profile]);
  const form = useForm<ProfileFormInput, unknown, ProfileFormValues>({
    resolver: zodResolver(profileSchema),
    defaultValues,
    mode: "onTouched",
  });
  const {
    register: baseRegister,
    control,
    handleSubmit,
    formState,
    setValue,
    getValues,
    trigger,
    setError,
    getFieldState,
  } = form;
  // Fields showing an error re-check on every change, so the message clears as the user fixes it
  // (instead of on blur, which shifts the layout under their next tap).
  const recheck = (name: Path<ProfileFormInput>) => {
    if (getFieldState(name).error) void trigger(name);
  };
  const register = (name: Path<ProfileFormInput>) => baseRegister(name, { onChange: () => recheck(name) });
  const choose = (name: Path<ProfileFormInput>, onChange: (value: string) => void) => (value: string) => {
    onChange(value);
    recheck(name);
  };
  const [step, setStep] = useState(0);
  const [formError, setFormError] = useState<string | null>(null);
  const unitSystem = useWatch({ control, name: "unitSystem" });
  const errors = formState.errors;
  const timezones = useMemo(() => {
    try {
      return Intl.supportedValuesOf("timeZone");
    } catch {
      return [getValues("timezone")];
    }
  }, [getValues]);

  function switchUnits(next: "metric" | "imperial") {
    const current = getValues();
    if (next === current.unitSystem) return;
    const weight = Number(current.weight);
    if (next === "imperial") {
      const cm = Number(current.heightCm);
      if (cm) {
        const { feet, inches } = cmToFeetInches(cm);
        setValue("heightFeet", String(feet));
        setValue("heightInches", String(inches));
      }
      if (weight) setValue("weight", String(Math.round(kgToLb(weight))));
    } else {
      const feet = Number(current.heightFeet);
      if (feet)
        setValue("heightCm", String(Math.round(feetInchesToCm(feet, Number(current.heightInches) || 0))));
      if (weight) setValue("weight", String(round1(lbToKg(weight))));
    }
    setValue("unitSystem", next);
  }

  async function submit(values: ProfileFormValues) {
    setFormError(null);
    try {
      await onSubmit(toProfilePayload(values));
    } catch (error) {
      setFormError(applyApiErrors(error, setError, API_FIELDS));
    }
  }

  async function next() {
    if (await trigger(STEP_FIELDS[0])) {
      setStep(1);
      requestAnimationFrame(() => document.getElementById("activity-legend")?.focus());
    }
  }

  const showAbout = !stepped || step === 0;
  const showRoutine = !stepped || step === 1;

  return (
    <form onSubmit={handleSubmit(submit)} noValidate className="grid gap-8">
      {showAbout && (
        <fieldset className="grid gap-5">
          <legend className="mb-1 font-heading text-2xl font-semibold">About you</legend>

          <Field label="Date of birth" htmlFor="dob" error={errors.dateOfBirth?.message}>
            <Input
              type="date"
              autoComplete="bday"
              {...fieldAria("dob", errors.dateOfBirth?.message)}
              {...register("dateOfBirth")}
            />
          </Field>

          <Controller
            control={control}
            name="sex"
            render={({ field }) => (
              <ChoiceCards
                legend="Sex used for calorie estimates"
                name={field.name}
                options={sexOptions}
                value={field.value}
                onChange={choose("sex", field.onChange)}
                error={errors.sex?.message}
                columns={3}
              />
            )}
          />
          <p className="-mt-3 text-sm text-muted-foreground">
            The BMR formula has separate versions for male and female bodies. &ldquo;Prefer not to say&rdquo;
            averages them, which is less precise.
          </p>

          <fieldset>
            <legend className="mb-2 text-sm font-semibold">Units</legend>
            <div
              className="inline-flex rounded-lg border bg-surface p-1"
              role="radiogroup"
              aria-label="Units"
            >
              {(["metric", "imperial"] as const).map((system) => (
                <button
                  key={system}
                  type="button"
                  role="radio"
                  aria-checked={unitSystem === system}
                  onClick={() => switchUnits(system)}
                  className={
                    unitSystem === system
                      ? "rounded-md bg-primary px-4 py-1.5 text-sm font-semibold text-primary-foreground"
                      : "rounded-md px-4 py-1.5 text-sm text-muted-foreground hover:text-foreground"
                  }
                >
                  {system === "metric" ? "cm / kg" : "ft / lb"}
                </button>
              ))}
            </div>
          </fieldset>

          <div className="grid gap-5 sm:grid-cols-2">
            {unitSystem === "metric" ? (
              <Field label="Height (cm)" htmlFor="height-cm" error={errors.heightCm?.message}>
                <Input
                  inputMode="decimal"
                  {...fieldAria("height-cm", errors.heightCm?.message)}
                  {...register("heightCm")}
                />
              </Field>
            ) : (
              <div className="grid grid-cols-2 gap-3">
                <Field label="Height (ft)" htmlFor="height-ft" error={errors.heightFeet?.message}>
                  <Input
                    inputMode="numeric"
                    {...fieldAria("height-ft", errors.heightFeet?.message)}
                    {...register("heightFeet")}
                  />
                </Field>
                <Field label="(in)" htmlFor="height-in" error={errors.heightInches?.message}>
                  <Input
                    inputMode="numeric"
                    {...fieldAria("height-in", errors.heightInches?.message)}
                    {...register("heightInches")}
                  />
                </Field>
              </div>
            )}
            <Field
              label={unitSystem === "metric" ? "Weight (kg)" : "Weight (lb)"}
              htmlFor="weight"
              error={errors.weight?.message}
            >
              <Input
                inputMode="decimal"
                {...fieldAria("weight", errors.weight?.message)}
                {...register("weight")}
              />
            </Field>
          </div>
        </fieldset>
      )}

      {showRoutine && (
        <fieldset className="grid gap-5">
          <legend
            id="activity-legend"
            tabIndex={-1}
            className="mb-1 font-heading text-2xl font-semibold outline-none"
          >
            Your routine
          </legend>
          <Controller
            control={control}
            name="activityLevel"
            render={({ field }) => (
              <ChoiceCards
                legend="How active are you on a typical week?"
                name={field.name}
                options={activityOptions}
                value={field.value}
                onChange={choose("activityLevel", field.onChange)}
                error={errors.activityLevel?.message}
              />
            )}
          />
          <Controller
            control={control}
            name="fitnessGoal"
            render={({ field }) => (
              <ChoiceCards
                legend="What's your main goal?"
                name={field.name}
                options={goalOptions}
                value={field.value}
                onChange={choose("fitnessGoal", field.onChange)}
                error={errors.fitnessGoal?.message}
                columns={2}
              />
            )}
          />
          <div className="grid gap-5 sm:grid-cols-2">
            <Field label="Diet" htmlFor="diet" error={errors.dietPreference?.message}>
              <NativeSelect
                {...fieldAria("diet", errors.dietPreference?.message)}
                {...register("dietPreference")}
              >
                <option value="" disabled>
                  Choose one
                </option>
                {dietOptions.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </NativeSelect>
            </Field>
            <Field label="Workout days per week" htmlFor="days" error={errors.workoutDaysPerWeek?.message}>
              <NativeSelect {...fieldAria("days")} {...register("workoutDaysPerWeek")}>
                {[0, 1, 2, 3, 4, 5, 6, 7].map((n) => (
                  <option key={n} value={n}>
                    {n === 0 ? "Not training yet" : `${n} ${n === 1 ? "day" : "days"}`}
                  </option>
                ))}
              </NativeSelect>
            </Field>
          </div>
          <Field
            label="Food allergies"
            htmlFor="allergies"
            hint="Optional. Separate with commas, e.g. peanuts, shellfish."
            error={errors.allergies?.message}
          >
            <Input {...fieldAria("allergies", errors.allergies?.message, true)} {...register("allergies")} />
          </Field>
          <Field
            label="Timezone"
            htmlFor="timezone"
            hint="Decides when your food diary rolls over to a new day."
            error={errors.timezone?.message}
          >
            <NativeSelect
              {...fieldAria("timezone", errors.timezone?.message, true)}
              {...register("timezone")}
            >
              {timezones.map((tz) => (
                <option key={tz} value={tz}>
                  {tz.replaceAll("_", " ")}
                </option>
              ))}
            </NativeSelect>
          </Field>
        </fieldset>
      )}

      <FormAlert message={formError} />

      <div className="flex flex-wrap gap-3">
        {stepped && step === 1 && (
          <Button type="button" variant="outline" size="lg" onClick={() => setStep(0)}>
            Back
          </Button>
        )}
        {stepped && step === 0 ? (
          <Button type="button" size="lg" onClick={next}>
            Continue
          </Button>
        ) : (
          <SubmitButton size="lg" pending={formState.isSubmitting} pendingLabel={pendingLabel}>
            {submitLabel}
          </SubmitButton>
        )}
      </div>
    </form>
  );
}
