"use client";

import { useMutation } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, CheckCircle2, Plus, Trash2 } from "lucide-react";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState, ErrorState, PageSkeleton } from "@/components/states";
import { Button } from "@/components/ui/button";
import { ExercisePicker } from "@/components/workout/exercise-picker";
import { api, errorMessage, type Schemas, unwrap } from "@/lib/api/client";
import { useInvalidateWorkouts, usePlan, WEEKDAYS } from "@/lib/api/workouts";
import { cn } from "@/lib/utils";

interface DraftExercise {
  key: string;
  exercise: Schemas["ExerciseBrief"];
  sets: number;
  repsMin: number;
  repsMax: number;
  rest: number;
}

interface DraftDay {
  name: string;
  isRest: boolean;
  exercises: DraftExercise[];
}

function toDraft(day: Schemas["PlanDayOut"]): DraftDay {
  return {
    name: day.name,
    isRest: day.is_rest_day,
    exercises: day.exercises.map((e) => ({
      key: e.id,
      exercise: e.exercise,
      sets: e.target_sets,
      repsMin: e.target_reps_min,
      repsMax: e.target_reps_max,
      rest: e.rest_seconds,
    })),
  };
}

export default function PlanEditorPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const plan = usePlan(id);
  const invalidate = useInvalidateWorkouts();

  const activate = useMutation({
    mutationFn: () =>
      unwrap(api.POST("/api/v1/workouts/plans/{plan_id}/activate", { params: { path: { plan_id: id } } })),
    onSuccess: async () => {
      await invalidate();
      toast.success("This is now your active plan");
    },
    onError: (error) => toast.error(errorMessage(error)),
  });
  const remove = useMutation({
    mutationFn: () =>
      unwrap(api.DELETE("/api/v1/workouts/plans/{plan_id}", { params: { path: { plan_id: id } } })),
    onSuccess: async () => {
      await invalidate();
      router.replace("/workouts/plans");
    },
    onError: (error) => toast.error(errorMessage(error)),
  });
  const rename = useMutation({
    mutationFn: (name: string) =>
      unwrap(
        api.PATCH("/api/v1/workouts/plans/{plan_id}", { params: { path: { plan_id: id } }, body: { name } }),
      ),
    onSuccess: () => void invalidate(),
    onError: (error) => toast.error(errorMessage(error)),
  });

  if (plan.isPending) return <PageSkeleton label="Loading plan" />;
  if (plan.error) return <ErrorState message={errorMessage(plan.error)} onRetry={() => plan.refetch()} />;
  const p = plan.data;
  if (p.is_template) {
    return (
      <EmptyState
        title="This is a template"
        description="Templates can't be edited. Use it from Workout plans to get your own copy."
        action={{ label: "Workout plans", href: "/workouts/plans" }}
      />
    );
  }

  return (
    <>
      <PageHeader
        title={p.name}
        description={`${p.training_days} training days a week. Changes apply to future workouts.`}
        actions={
          p.is_active ? (
            <span className="inline-flex items-center gap-1 font-semibold text-primary">
              <CheckCircle2 className="size-4" aria-hidden /> Active plan
            </span>
          ) : (
            <Button onClick={() => activate.mutate()} disabled={activate.isPending}>
              Make active
            </Button>
          )
        }
      />
      <div className="grid gap-4">
        <form
          className="flex max-w-md items-end gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            const name = new FormData(e.currentTarget).get("name")?.toString().trim();
            if (name) rename.mutate(name);
          }}
        >
          <label className="grid flex-1 gap-1 text-sm font-semibold">
            Plan name
            <input
              name="name"
              defaultValue={p.name}
              maxLength={80}
              className="h-11 rounded-lg border border-input bg-surface px-3 text-base font-normal"
            />
          </label>
          <Button type="submit" variant="outline" disabled={rename.isPending}>
            Rename
          </Button>
        </form>

        {p.days.map((day) => (
          <DayEditor key={`${day.weekday}-${day.id ?? "new"}`} planId={p.id} day={day} />
        ))}

        <Button
          variant="ghost"
          className="justify-self-start text-destructive"
          onClick={() => window.confirm(`Delete ${p.name}? Past workouts are kept.`) && remove.mutate()}
        >
          <Trash2 aria-hidden /> Delete plan
        </Button>
      </div>
    </>
  );
}

function NumberField({
  label,
  value,
  onChange,
  min,
  max,
}: {
  label: string;
  value: number;
  onChange: (v: number) => void;
  min: number;
  max: number;
}) {
  return (
    <label className="grid gap-0.5 text-xs text-muted-foreground">
      {label}
      <input
        inputMode="numeric"
        value={Number.isFinite(value) ? value : ""}
        onChange={(e) => {
          const n = Number(e.target.value);
          if (e.target.value === "" || Number.isFinite(n)) onChange(Math.min(max, Math.max(min, n || min)));
        }}
        className="h-10 w-16 rounded-md border border-input bg-surface text-center numeric text-base text-foreground"
      />
    </label>
  );
}

function DayEditor({ planId, day }: { planId: string; day: Schemas["PlanDayOut"] }) {
  const [draft, setDraft] = useState<DraftDay>(() => toDraft(day));
  const [dirty, setDirty] = useState(false);
  const [picking, setPicking] = useState(false);
  const invalidate = useInvalidateWorkouts();
  const headingId = `day-${day.weekday}`;

  const update = (fn: (d: DraftDay) => DraftDay) => {
    setDraft(fn);
    setDirty(true);
  };
  const updateExercise = (key: string, patch: Partial<DraftExercise>) =>
    update((d) => ({ ...d, exercises: d.exercises.map((e) => (e.key === key ? { ...e, ...patch } : e)) }));
  const move = (index: number, delta: number) =>
    update((d) => {
      const list = [...d.exercises];
      const [item] = list.splice(index, 1);
      list.splice(index + delta, 0, item);
      return { ...d, exercises: list };
    });

  const save = useMutation({
    mutationFn: () =>
      unwrap(
        api.PUT("/api/v1/workouts/plans/{plan_id}/days/{weekday}", {
          params: { path: { plan_id: planId, weekday: day.weekday } },
          body: {
            name: draft.name.trim() || (draft.isRest ? "Rest" : WEEKDAYS[day.weekday]),
            is_rest_day: draft.isRest,
            exercises: draft.exercises.map((e) => ({
              exercise_id: e.exercise.id,
              target_sets: e.sets,
              target_reps_min: Math.min(e.repsMin, e.repsMax),
              target_reps_max: Math.max(e.repsMin, e.repsMax),
              rest_seconds: e.rest,
            })),
          },
        }),
      ),
    onSuccess: async () => {
      setDirty(false);
      await invalidate();
      toast.success(`${WEEKDAYS[day.weekday]} saved`);
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  return (
    <section
      aria-labelledby={headingId}
      className={cn("rounded-xl border bg-card", dirty && "border-turmeric")}
    >
      <header className="flex flex-wrap items-end gap-3 border-b px-4 py-3">
        <h2 id={headingId} className="w-full text-sm font-semibold text-muted-foreground">
          {WEEKDAYS[day.weekday]}
        </h2>
        <label className="grid flex-1 gap-1 text-sm">
          <span className="sr-only">Day name</span>
          <input
            value={draft.name}
            onChange={(e) => update((d) => ({ ...d, name: e.target.value }))}
            maxLength={60}
            className="h-10 w-full rounded-md border border-input bg-surface px-3 font-heading text-xl"
          />
        </label>
        <label className="flex h-10 items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={draft.isRest}
            onChange={(e) =>
              update((d) => ({
                ...d,
                isRest: e.target.checked,
                name: e.target.checked ? "Rest" : d.name === "Rest" ? "Workout" : d.name,
              }))
            }
            className="size-4 accent-[var(--leaf)]"
          />
          Rest day
        </label>
      </header>

      {!draft.isRest && (
        <ol className="divide-y">
          {draft.exercises.map((e, i) => (
            <li key={e.key} className="grid gap-2 px-4 py-3">
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold">
                  {i + 1}. {e.exercise.name}
                </span>
                <span className="flex">
                  <Button
                    variant="ghost"
                    size="icon"
                    onClick={() => move(i, -1)}
                    disabled={i === 0}
                    aria-label={`Move ${e.exercise.name} up`}
                  >
                    <ArrowUp />
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon"
                    onClick={() => move(i, 1)}
                    disabled={i === draft.exercises.length - 1}
                    aria-label={`Move ${e.exercise.name} down`}
                  >
                    <ArrowDown />
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon"
                    onClick={() =>
                      update((d) => ({ ...d, exercises: d.exercises.filter((x) => x.key !== e.key) }))
                    }
                    aria-label={`Remove ${e.exercise.name}`}
                  >
                    <Trash2 />
                  </Button>
                </span>
              </div>
              <div className="flex flex-wrap gap-3">
                <NumberField
                  label="Sets"
                  value={e.sets}
                  min={1}
                  max={20}
                  onChange={(v) => updateExercise(e.key, { sets: v })}
                />
                <NumberField
                  label={e.exercise.tracking_type === "duration" ? "Min sec" : "Min reps"}
                  value={e.repsMin}
                  min={1}
                  max={100}
                  onChange={(v) => updateExercise(e.key, { repsMin: v })}
                />
                <NumberField
                  label={e.exercise.tracking_type === "duration" ? "Max sec" : "Max reps"}
                  value={e.repsMax}
                  min={1}
                  max={100}
                  onChange={(v) => updateExercise(e.key, { repsMax: v })}
                />
                <NumberField
                  label="Rest sec"
                  value={e.rest}
                  min={0}
                  max={900}
                  onChange={(v) => updateExercise(e.key, { rest: v })}
                />
              </div>
            </li>
          ))}
        </ol>
      )}

      <footer className="flex flex-wrap gap-2 border-t px-3 py-2">
        {!draft.isRest && (
          <Button variant="ghost" size="sm" className="text-primary" onClick={() => setPicking(true)}>
            <Plus aria-hidden /> Add exercise
          </Button>
        )}
        {dirty && (
          <Button size="sm" className="ml-auto" onClick={() => save.mutate()} disabled={save.isPending}>
            Save {WEEKDAYS[day.weekday]}
          </Button>
        )}
      </footer>

      <ExercisePicker
        open={picking}
        onOpenChange={setPicking}
        exclude={draft.exercises.map((e) => e.exercise.id)}
        title={`Add to ${WEEKDAYS[day.weekday]}`}
        onPick={(exercise) => {
          setPicking(false);
          const timed = exercise.tracking_type === "duration";
          update((d) => ({
            ...d,
            exercises: [
              ...d.exercises,
              {
                key: crypto.randomUUID(),
                exercise,
                sets: 3,
                repsMin: timed ? 30 : 8,
                repsMax: timed ? 60 : 12,
                rest: 90,
              },
            ],
          }));
        }}
      />
    </section>
  );
}
