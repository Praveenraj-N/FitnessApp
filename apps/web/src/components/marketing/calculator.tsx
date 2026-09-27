"use client";

import Link from "next/link";
import { useState } from "react";

import { ChoiceCards, Field, FormAlert, NativeSelect, SubmitButton } from "@/components/forms/field";
import { Input } from "@/components/ui/input";
import { api, errorMessage, type Schemas, unwrap } from "@/lib/api/client";
import { feetInchesToCm, lbToKg, round1, type UnitSystem } from "@/lib/units";
import { activityOptions, goalOptions, sexOptions } from "@/lib/validation/profile";

type Mode = "bmi" | "tdee";
type Result = { kind: "bmi"; data: Schemas["BmiOut"] } | { kind: "tdee"; data: Schemas["TdeeResponse"] };

const nf = new Intl.NumberFormat("en-IN");

export function Calculator({ mode }: { mode: Mode }) {
  const [units, setUnits] = useState<UnitSystem>("metric");
  const [values, setValues] = useState({
    heightCm: "",
    feet: "",
    inches: "",
    weight: "",
    age: "",
    sex: "",
    activity: "moderate",
    goal: "maintenance",
  });
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [result, setResult] = useState<Result | null>(null);

  const set = (key: keyof typeof values) => (value: string) => setValues((v) => ({ ...v, [key]: value }));

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    const heightCm =
      units === "metric"
        ? Number(values.heightCm)
        : feetInchesToCm(Number(values.feet), Number(values.inches) || 0);
    const weightKg = units === "metric" ? Number(values.weight) : lbToKg(Number(values.weight));
    if (!(heightCm >= 50 && heightCm <= 280))
      return setError("Enter a height between 50 and 280 cm (1′8″ to 9′2″).");
    if (!(weightKg >= 20 && weightKg <= 500)) return setError("Enter a weight between 20 and 500 kg.");
    const body = { height_cm: round1(heightCm), weight_kg: round1(weightKg) };

    setPending(true);
    try {
      if (mode === "bmi") {
        setResult({ kind: "bmi", data: await unwrap(api.POST("/api/v1/tools/bmi", { body })) });
      } else {
        const age = Number(values.age);
        if (!(age >= 18 && age <= 100)) return setError("Enter an age between 18 and 100.");
        if (!values.sex) return setError("Choose the sex used for the calculation.");
        setResult({
          kind: "tdee",
          data: await unwrap(
            api.POST("/api/v1/tools/tdee", {
              body: {
                ...body,
                age,
                sex_for_calculation: values.sex as Schemas["TdeeRequest"]["sex_for_calculation"],
                activity_level: values.activity as Schemas["TdeeRequest"]["activity_level"],
                fitness_goal: values.goal as NonNullable<Schemas["TdeeRequest"]["fitness_goal"]>,
              },
            }),
          ),
        });
      }
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="grid gap-8 md:grid-cols-2 md:gap-12">
      <form onSubmit={submit} noValidate className="grid content-start gap-5">
        <div
          className="inline-flex justify-self-start rounded-lg border bg-surface p-1"
          role="radiogroup"
          aria-label="Units"
        >
          {(["metric", "imperial"] as const).map((u) => (
            <button
              key={u}
              type="button"
              role="radio"
              aria-checked={units === u}
              onClick={() => setUnits(u)}
              className={
                units === u
                  ? "rounded-md bg-primary px-4 py-1.5 text-sm font-semibold text-primary-foreground"
                  : "rounded-md px-4 py-1.5 text-sm text-muted-foreground hover:text-foreground"
              }
            >
              {u === "metric" ? "cm / kg" : "ft / lb"}
            </button>
          ))}
        </div>

        <div className="grid grid-cols-2 gap-4">
          {units === "metric" ? (
            <Field label="Height (cm)" htmlFor="c-height">
              <Input
                id="c-height"
                inputMode="decimal"
                value={values.heightCm}
                onChange={(e) => set("heightCm")(e.target.value)}
              />
            </Field>
          ) : (
            <div className="grid grid-cols-2 gap-2">
              <Field label="Height (ft)" htmlFor="c-ft">
                <Input
                  id="c-ft"
                  inputMode="numeric"
                  value={values.feet}
                  onChange={(e) => set("feet")(e.target.value)}
                />
              </Field>
              <Field label="(in)" htmlFor="c-in">
                <Input
                  id="c-in"
                  inputMode="numeric"
                  value={values.inches}
                  onChange={(e) => set("inches")(e.target.value)}
                />
              </Field>
            </div>
          )}
          <Field label={units === "metric" ? "Weight (kg)" : "Weight (lb)"} htmlFor="c-weight">
            <Input
              id="c-weight"
              inputMode="decimal"
              value={values.weight}
              onChange={(e) => set("weight")(e.target.value)}
            />
          </Field>
        </div>

        {mode === "tdee" && (
          <>
            <Field label="Age" htmlFor="c-age">
              <Input
                id="c-age"
                inputMode="numeric"
                value={values.age}
                onChange={(e) => set("age")(e.target.value)}
                className="max-w-32"
              />
            </Field>
            <ChoiceCards
              legend="Sex used for the formula"
              name="c-sex"
              options={sexOptions}
              value={values.sex}
              onChange={set("sex")}
              columns={3}
            />
            <Field label="Activity level" htmlFor="c-activity">
              <NativeSelect
                id="c-activity"
                value={values.activity}
                onChange={(e) => set("activity")(e.target.value)}
              >
                {activityOptions.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label} ({o.hint.toLowerCase()})
                  </option>
                ))}
              </NativeSelect>
            </Field>
            <Field label="Goal" htmlFor="c-goal">
              <NativeSelect id="c-goal" value={values.goal} onChange={(e) => set("goal")(e.target.value)}>
                {goalOptions.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </NativeSelect>
            </Field>
          </>
        )}

        <FormAlert message={error} />
        <SubmitButton size="lg" className="justify-self-start" pending={pending} pendingLabel="Calculating…">
          Calculate
        </SubmitButton>
      </form>

      <div aria-live="polite">
        {result?.kind === "bmi" && (
          <section className="grid gap-3 rounded-2xl bg-leaf p-6 text-primary-foreground dark:bg-leaf-soft dark:text-foreground">
            <h2 className="text-2xl">Your BMI</h2>
            <p>
              <span className="numeric text-6xl">{result.data.bmi}</span>{" "}
              <span className="text-lg capitalize">{result.data.category}</span>
            </p>
            <p className="text-sm opacity-90">{result.data.explanation}</p>
          </section>
        )}
        {result?.kind === "tdee" && (
          <section className="grid gap-4 rounded-2xl bg-leaf p-6 text-primary-foreground dark:bg-leaf-soft dark:text-foreground">
            <h2 className="text-2xl">Your estimates</h2>
            <dl className="grid grid-cols-2 gap-4">
              <div>
                <dt className="text-sm opacity-85">BMR (at rest)</dt>
                <dd className="numeric text-4xl">{nf.format(result.data.bmr)}</dd>
              </div>
              <div>
                <dt className="text-sm opacity-85">TDEE (daily burn)</dt>
                <dd className="numeric text-4xl">{nf.format(result.data.tdee)}</dd>
              </div>
              <div className="col-span-2">
                <dt className="text-sm opacity-85">Suggested daily target</dt>
                <dd>
                  <span className="numeric text-4xl">
                    {nf.format(result.data.suggested_targets.calories)}
                  </span>{" "}
                  kcal with {Math.round(result.data.suggested_targets.protein_g)} g protein
                </dd>
              </div>
            </dl>
            {result.data.suggested_targets.warnings.map((w) => (
              <p key={w} className="rounded-lg bg-white/10 px-3 py-2 text-sm">
                {w}
              </p>
            ))}
            <p className="text-sm opacity-90">{result.data.disclaimer}</p>
            <Link href="/register" className="font-semibold underline underline-offset-4">
              Track against this target, free
            </Link>
          </section>
        )}
      </div>
    </div>
  );
}
