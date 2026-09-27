"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useForm } from "react-hook-form";

import { Field, fieldAria, FormAlert, SubmitButton } from "@/components/forms/field";
import { ErrorState, PageSkeleton } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api, errorMessage, type Schemas, unwrap } from "@/lib/api/client";
import { queryKeys, useMetrics } from "@/lib/api/queries";
import { applyApiErrors } from "@/lib/forms";
import {
  goalOptions,
  manualTargetsSchema,
  type ManualTargetsInput,
  type ManualTargetsValues,
} from "@/lib/validation/profile";

const nf = new Intl.NumberFormat("en-IN");

interface TargetsReviewProps {
  /** Called with any safety warnings from the API after targets are saved. */
  onSaved: (result: Schemas["GoalResult"]) => void;
  saveLabel?: string;
}

export function TargetsReview({ onSaved, saveLabel = "Use these targets" }: TargetsReviewProps) {
  const metrics = useMetrics();
  const queryClient = useQueryClient();
  const [adjusting, setAdjusting] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (metrics.isPending) return <PageSkeleton label="Calculating your estimates" />;
  if (metrics.error)
    return <ErrorState message={errorMessage(metrics.error)} onRetry={() => metrics.refetch()} />;

  const m = metrics.data;
  const t = m.suggested_targets;
  const goalLabel = goalOptions.find((g) => g.value === t.goal)?.label ?? t.goal;

  async function saved(result: Schemas["GoalResult"]) {
    await queryClient.invalidateQueries({ queryKey: queryKeys.me });
    onSaved(result);
  }

  async function acceptSuggested() {
    setSaving(true);
    setError(null);
    try {
      await saved(await unwrap(api.POST("/api/v1/users/me/goals", { body: { source: "calculated" } })));
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="grid gap-6">
      <section aria-labelledby="estimates-heading" className="grid gap-4">
        <h2 id="estimates-heading" className="text-2xl">
          Your estimates
        </h2>
        <dl className="grid gap-3 sm:grid-cols-3">
          <Estimate
            label="BMI"
            value={String(m.bmi.bmi)}
            note={m.bmi.category}
            explanation={m.bmi.explanation}
          />
          <Estimate
            label="BMR"
            value={`${nf.format(m.bmr.bmr)} kcal`}
            note="at rest"
            explanation={m.bmr.explanation}
          />
          <Estimate
            label="Daily burn (TDEE)"
            value={`${nf.format(m.tdee.tdee)} kcal`}
            note="with activity"
            explanation={m.tdee.explanation}
          />
        </dl>
      </section>

      <section
        aria-labelledby="targets-heading"
        className="grid gap-4 rounded-2xl bg-leaf p-5 text-primary-foreground md:p-6 dark:bg-leaf-soft dark:text-foreground"
      >
        <div>
          <h2 id="targets-heading" className="text-2xl">
            Suggested daily targets
          </h2>
          <p className="opacity-85">For your goal: {goalLabel.toLowerCase()}.</p>
        </div>
        <dl className="grid grid-cols-2 gap-4 sm:grid-cols-4">
          <Target label="Calories" value={nf.format(t.calories)} unit="kcal" />
          <Target label="Protein" value={String(Math.round(t.protein_g))} unit="g" />
          <Target label="Carbs" value={String(Math.round(t.carbs_g))} unit="g" />
          <Target label="Fat" value={String(Math.round(t.fat_g))} unit="g" />
        </dl>
        {t.warnings.map((w) => (
          <p key={w} className="rounded-lg bg-white/10 px-3 py-2 text-sm">
            {w}
          </p>
        ))}
      </section>

      <p className="text-sm text-muted-foreground">{m.disclaimer}</p>

      <FormAlert message={error} />

      {adjusting ? (
        <ManualTargetsForm suggestion={t} onSaved={saved} onCancel={() => setAdjusting(false)} />
      ) : (
        <div className="flex flex-wrap gap-3">
          <Button size="lg" onClick={acceptSuggested} disabled={saving} aria-busy={saving}>
            {saving ? "Saving…" : saveLabel}
          </Button>
          <Button size="lg" variant="outline" onClick={() => setAdjusting(true)}>
            Adjust targets
          </Button>
        </div>
      )}
    </div>
  );
}

function Estimate({
  label,
  value,
  note,
  explanation,
}: {
  label: string;
  value: string;
  note: string;
  explanation: string;
}) {
  return (
    <div className="rounded-xl border bg-card p-4">
      <dt className="text-sm text-muted-foreground">{label}</dt>
      <dd className="grid gap-1">
        <span className="numeric text-3xl">{value}</span>
        <span className="text-sm font-semibold first-letter:uppercase">{note}</span>
        <details className="text-sm text-muted-foreground">
          <summary className="cursor-pointer text-primary select-none">How this is calculated</summary>
          <p className="mt-1">{explanation}</p>
        </details>
      </dd>
    </div>
  );
}

function Target({ label, value, unit }: { label: string; value: string; unit: string }) {
  return (
    <div>
      <dt className="text-sm opacity-85">{label}</dt>
      <dd>
        <span className="numeric text-4xl">{value}</span> <span className="text-sm opacity-85">{unit}</span>
      </dd>
    </div>
  );
}

function ManualTargetsForm({
  suggestion,
  onSaved,
  onCancel,
}: {
  suggestion: Schemas["TargetsOut"];
  onSaved: (result: Schemas["GoalResult"]) => Promise<void>;
  onCancel: () => void;
}) {
  const [formError, setFormError] = useState<string | null>(null);
  const { register, handleSubmit, formState, setError } = useForm<
    ManualTargetsInput,
    unknown,
    ManualTargetsValues
  >({
    resolver: zodResolver(manualTargetsSchema),
    defaultValues: {
      calories: suggestion.calories,
      protein: Math.round(suggestion.protein_g),
      carbs: Math.round(suggestion.carbs_g),
      fat: Math.round(suggestion.fat_g),
    },
  });
  const e = formState.errors;

  async function submit(v: ManualTargetsValues) {
    setFormError(null);
    try {
      await onSaved(
        await unwrap(
          api.POST("/api/v1/users/me/goals", {
            body: {
              source: "manual",
              target_calories: v.calories,
              protein_g: v.protein,
              carbs_g: v.carbs,
              fat_g: v.fat,
            },
          }),
        ),
      );
    } catch (err) {
      setFormError(
        applyApiErrors(err, setError, {
          target_calories: "calories",
          protein_g: "protein",
          carbs_g: "carbs",
          fat_g: "fat",
        }),
      );
    }
  }

  return (
    <form onSubmit={handleSubmit(submit)} noValidate className="grid gap-5 rounded-xl border bg-card p-5">
      <h3 className="text-xl">Your own targets</h3>
      <div className="grid gap-4 sm:grid-cols-4">
        <Field label="Calories (kcal)" htmlFor="t-cal" error={e.calories?.message}>
          <Input inputMode="numeric" {...fieldAria("t-cal", e.calories?.message)} {...register("calories")} />
        </Field>
        <Field label="Protein (g)" htmlFor="t-pro" error={e.protein?.message}>
          <Input inputMode="numeric" {...fieldAria("t-pro", e.protein?.message)} {...register("protein")} />
        </Field>
        <Field label="Carbs (g)" htmlFor="t-carb" error={e.carbs?.message}>
          <Input inputMode="numeric" {...fieldAria("t-carb", e.carbs?.message)} {...register("carbs")} />
        </Field>
        <Field label="Fat (g)" htmlFor="t-fat" error={e.fat?.message}>
          <Input inputMode="numeric" {...fieldAria("t-fat", e.fat?.message)} {...register("fat")} />
        </Field>
      </div>
      <FormAlert message={formError} />
      <div className="flex flex-wrap gap-3">
        <SubmitButton pending={formState.isSubmitting} pendingLabel="Saving…">
          Save my targets
        </SubmitButton>
        <Button type="button" variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
