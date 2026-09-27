"use client";

import { ShieldAlert, Trophy } from "lucide-react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useParams } from "next/navigation";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState, ErrorState, PageSkeleton } from "@/components/states";
import { Skeleton } from "@/components/ui/skeleton";
import type { Schemas } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/client";
import { formatKg, PR_LABELS, recordValue, useExerciseHistory } from "@/lib/api/workouts";

const ProgressLineChart = dynamic(() => import("@/components/workout/progress-line-chart"), {
  ssr: false,
  loading: () => <Skeleton className="h-[220px] w-full" />,
});

const shortDay = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", timeZone: "UTC" });

function setText(s: Schemas["SetOut"], tracking: Schemas["TrackingType"]) {
  if (tracking === "weight_reps") return `${formatKg(s.weight_kg ?? 0)} × ${s.reps}`;
  if (tracking === "reps") return `${s.reps}`;
  if (tracking === "duration") return `${s.duration_seconds}s`;
  return `${((s.distance_m ?? 0) / 1000).toFixed(1)} km`;
}

export default function ExerciseDetailPage() {
  const { slug } = useParams<{ slug: string }>();
  const history = useExerciseHistory(slug);

  if (history.isPending) return <PageSkeleton label="Loading exercise" />;
  if (history.error)
    return <ErrorState message={errorMessage(history.error)} onRetry={() => history.refetch()} />;
  const { exercise, sessions, records } = history.data;
  const trend = [...sessions]
    .reverse()
    .filter((s) => s.est_1rm !== null)
    .map((s) => ({ label: shortDay.format(new Date(`${s.session_date}T00:00:00Z`)), value: s.est_1rm! }));

  return (
    <>
      <PageHeader
        title={exercise.name}
        description={
          <span className="capitalize">
            {exercise.primary_muscle.name}
            {exercise.secondary_muscles.length
              ? ` (also ${exercise.secondary_muscles.map((m) => m.name.toLowerCase()).join(", ")})`
              : ""}
            . {exercise.equipment.replaceAll("_", " ")}, {exercise.difficulty}.
          </span>
        }
      />
      <div className="grid gap-6 lg:grid-cols-[1fr_1fr]">
        <section
          aria-labelledby="how-heading"
          className="grid content-start gap-3 rounded-xl border bg-card p-5"
        >
          <h2 id="how-heading" className="text-2xl">
            How to do it
          </h2>
          {exercise.description && <p className="text-muted-foreground">{exercise.description}</p>}
          {exercise.instructions.length > 0 && (
            <ol className="grid list-decimal gap-2 pl-5">
              {exercise.instructions.map((step) => (
                <li key={step}>{step}</li>
              ))}
            </ol>
          )}
          {exercise.safety_notes && (
            <p className="flex gap-2 rounded-lg bg-turmeric-soft px-3 py-2 text-sm">
              <ShieldAlert className="mt-0.5 size-4 shrink-0" aria-hidden />
              {exercise.safety_notes}
            </p>
          )}
        </section>

        <section
          aria-labelledby="records-heading"
          className="grid content-start gap-3 rounded-xl border bg-card p-5"
        >
          <h2 id="records-heading" className="text-2xl">
            Your records
          </h2>
          {records.length ? (
            <dl className="grid gap-2 sm:grid-cols-2">
              {records.map((r) => (
                <div key={r.record_type} className="rounded-lg bg-muted/60 px-3 py-2">
                  <dt className="flex items-center gap-1 text-sm text-muted-foreground">
                    <Trophy className="size-3.5 text-turmeric" aria-hidden /> {PR_LABELS[r.record_type]}
                  </dt>
                  <dd className="numeric text-xl">{recordValue(r)}</dd>
                </div>
              ))}
            </dl>
          ) : (
            <EmptyState
              title="No records yet"
              description="Log this exercise in a workout and your bests appear here."
            />
          )}
          {trend.length >= 2 && (
            <div>
              <h3 className="mb-1 font-semibold">Estimated 1RM over time</h3>
              <p className="mb-2 text-sm text-muted-foreground">
                An estimate from your best set each session (Epley formula, sets of 1–12 reps).
              </p>
              <ProgressLineChart data={trend} unit="kg" />
            </div>
          )}
        </section>
      </div>

      <section aria-labelledby="sessions-heading" className="mt-6 grid gap-3">
        <h2 id="sessions-heading" className="text-2xl">
          History
        </h2>
        {sessions.length ? (
          <ul className="divide-y rounded-xl border bg-card">
            {sessions.map((s) => (
              <li key={s.session_id}>
                <Link
                  href={`/workouts/session/${s.session_id}`}
                  className="grid gap-0.5 px-4 py-3 hover:bg-muted/60"
                >
                  <span className="flex justify-between gap-3">
                    <span className="font-semibold">
                      {shortDay.format(new Date(`${s.session_date}T00:00:00Z`))}
                    </span>
                    {s.volume_kg > 0 && (
                      <span className="numeric text-muted-foreground">
                        {new Intl.NumberFormat("en-IN").format(s.volume_kg)} kg
                      </span>
                    )}
                  </span>
                  <span className="text-sm text-muted-foreground">
                    {s.sets.map((x) => setText(x, exercise.tracking_type)).join(", ")}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState
            title="Not logged yet"
            description="Add it to a workout plan or an empty workout to start tracking."
            action={{ label: "Today's workout", href: "/workouts/today" }}
          />
        )}
      </section>
    </>
  );
}
