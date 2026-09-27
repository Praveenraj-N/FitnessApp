"use client";

import { CalendarDays, Coffee, Dumbbell, Flame, Play, Trophy } from "lucide-react";
import Link from "next/link";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState, ErrorState, PageSkeleton } from "@/components/states";
import { Button, buttonVariants } from "@/components/ui/button";
import { errorMessage, type Schemas } from "@/lib/api/client";
import { formatKg, PR_LABELS, recordValue, useToday, WEEKDAYS } from "@/lib/api/workouts";
import { useStartWorkout } from "@/lib/workouts/use-start-workout";
import { cn } from "@/lib/utils";

function targetText(t: Schemas["Target"] | null | undefined, tracking: Schemas["TrackingType"]) {
  if (!t) return "";
  const reps = t.reps_min === t.reps_max ? `${t.reps_min}` : `${t.reps_min}–${t.reps_max}`;
  return `${t.sets} × ${reps}${tracking === "duration" ? " s" : ""}`;
}

export default function TodayPage() {
  const today = useToday();
  const start = useStartWorkout();

  if (today.isPending) return <PageSkeleton label="Loading today's workout" />;
  if (today.error) return <ErrorState message={errorMessage(today.error)} onRetry={() => today.refetch()} />;
  const t = today.data;
  const trainingDay = t.day && !t.day.is_rest_day && t.day.exercises.length > 0;

  return (
    <>
      <PageHeader
        title={trainingDay ? t.day!.name : "Today's workout"}
        description={t.plan ? `${WEEKDAYS[t.weekday]} in ${t.plan.name}` : WEEKDAYS[t.weekday]}
        actions={
          t.plan ? (
            <Link href={`/workouts/plans/${t.plan.id}`} className={buttonVariants({ variant: "outline" })}>
              <CalendarDays aria-hidden /> Edit plan
            </Link>
          ) : null
        }
      />

      <div className="grid gap-5">
        {t.active_session && (
          <section className="flex flex-wrap items-center justify-between gap-3 rounded-xl border-2 border-primary bg-accent p-4">
            <div>
              <p className="font-semibold">{t.active_session.name} is in progress</p>
              <p className="text-sm text-muted-foreground">
                {t.active_session.sets_count} sets logged so far
              </p>
            </div>
            <Link
              href={`/workouts/session/${t.active_session.id}`}
              className={buttonVariants({ size: "lg" })}
            >
              Resume workout
            </Link>
          </section>
        )}

        <dl className="grid grid-cols-3 gap-3">
          <div className="rounded-xl border bg-card p-4">
            <dt className="text-sm text-muted-foreground">This week</dt>
            <dd>
              <span className="numeric text-3xl">{t.week.completed}</span> / {t.week.target} workouts
            </dd>
          </div>
          <div className="rounded-xl border bg-card p-4">
            <dt className="flex items-center gap-1 text-sm text-muted-foreground">
              <Flame className="size-4 text-turmeric" aria-hidden /> Week streak
            </dt>
            <dd>
              <span className="numeric text-3xl">{t.week.streak_weeks}</span>{" "}
              {t.week.streak_weeks === 1 ? "week" : "weeks"}
            </dd>
          </div>
          <div className="rounded-xl border bg-card p-4">
            <dt className="text-sm text-muted-foreground">Done today</dt>
            <dd className="numeric text-3xl">{t.completed_today.length}</dd>
          </div>
        </dl>

        {!t.plan ? (
          <section className="rounded-xl border bg-card p-5">
            <EmptyState
              icon={CalendarDays}
              title="No workout plan yet"
              description="Pick a weekly split and each day's workout is ready for you, with targets and suggested weights."
              action={{ label: "Choose a plan", href: "/workouts/plans" }}
            />
          </section>
        ) : trainingDay ? (
          <section aria-labelledby="plan-heading" className="rounded-xl border bg-card">
            <h2 id="plan-heading" className="sr-only">
              Planned exercises
            </h2>
            <ol className="divide-y">
              {t.exercises.map((block) => {
                const prev = block.previous?.sets;
                return (
                  <li key={block.exercise.id} className="grid gap-1 px-4 py-3">
                    <div className="flex items-baseline justify-between gap-3">
                      <Link
                        href={`/workouts/exercises/${block.exercise.slug}`}
                        className="font-semibold hover:underline"
                      >
                        {block.exercise.name}
                      </Link>
                      <span className="shrink-0 text-sm text-muted-foreground">
                        {targetText(block.target, block.exercise.tracking_type)}
                      </span>
                    </div>
                    <p className="text-sm text-muted-foreground">
                      {block.suggestion.weight_kg !== null
                        ? `Suggested: ${formatKg(block.suggestion.weight_kg)} kg`
                        : block.suggestion.kind === "first_time"
                          ? "First time: find a weight you can control"
                          : prev?.length
                            ? `Last time: ${prev.length} sets`
                            : ""}
                    </p>
                  </li>
                );
              })}
            </ol>
            <div className="border-t p-4">
              <Button
                size="lg"
                className="w-full sm:w-auto"
                onClick={() => start.mutate({ planDayId: t.day!.id })}
                disabled={start.isPending || !!t.active_session}
              >
                <Play aria-hidden /> Start {t.day!.name}
              </Button>
            </div>
          </section>
        ) : (
          <section className="rounded-xl border bg-card p-5">
            <EmptyState
              icon={Coffee}
              title="Rest day"
              description="Recovery is when you get stronger. If you'd still like to train, start any day from your plan or an empty workout."
            />
            <div className="mt-4 flex flex-wrap gap-2">
              {t.plan.days
                .filter((d) => !d.is_rest_day && d.exercises.length && d.id)
                .map((d) => (
                  <Button
                    key={d.weekday}
                    variant="outline"
                    onClick={() => start.mutate({ planDayId: d.id })}
                    disabled={start.isPending || !!t.active_session}
                  >
                    {d.name}
                  </Button>
                ))}
            </div>
          </section>
        )}

        <Button
          variant="ghost"
          className="justify-self-start"
          onClick={() => start.mutate({ name: "Workout" })}
          disabled={start.isPending || !!t.active_session}
        >
          <Dumbbell aria-hidden /> Start an empty workout
        </Button>

        {t.recent_records.length > 0 && (
          <section aria-labelledby="recent-prs" className="rounded-xl border bg-card p-4">
            <h2 id="recent-prs" className="mb-2 text-2xl">
              Recent records
            </h2>
            <ul className="grid gap-2">
              {t.recent_records.map((r) => (
                <li
                  key={`${r.session_id}-${r.exercise_id}-${r.record_type}`}
                  className="flex items-center gap-2"
                >
                  <Trophy className="size-4 shrink-0 text-turmeric" aria-hidden />
                  <span>
                    <strong>{r.exercise_name}</strong>{" "}
                    <span className={cn("text-sm text-muted-foreground")}>
                      {PR_LABELS[r.record_type]}: {recordValue(r)}
                    </span>
                  </span>
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>
    </>
  );
}
