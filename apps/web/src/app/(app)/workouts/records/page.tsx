"use client";

import { Dumbbell, Flame, Lock, Medal, Soup, Trophy } from "lucide-react";
import Link from "next/link";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState, ErrorState, PageSkeleton } from "@/components/states";
import { errorMessage } from "@/lib/api/client";
import { PR_LABELS, recordValue, useAchievements, useRecords } from "@/lib/api/workouts";
import { cn } from "@/lib/utils";

const ICONS = { dumbbell: Dumbbell, medal: Medal, trophy: Trophy, flame: Flame, soup: Soup } as const;
const day = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short" });

export default function RecordsPage() {
  const records = useRecords();
  const achievements = useAchievements();

  return (
    <>
      <PageHeader
        title="Personal records"
        description="Your bests, tracked automatically each time you finish a workout."
      />
      {records.isPending ? (
        <PageSkeleton label="Loading records" />
      ) : records.error ? (
        <ErrorState message={errorMessage(records.error)} onRetry={() => records.refetch()} />
      ) : records.data.exercises.length === 0 ? (
        <section className="rounded-xl border bg-card p-5">
          <EmptyState
            icon={Trophy}
            title="No records yet"
            description="Your first workout sets the baseline. Beat it next time and it shows up here."
            action={{ label: "Today's workout", href: "/workouts/today" }}
          />
        </section>
      ) : (
        <div className="grid gap-6 lg:grid-cols-[1fr_20rem]">
          <ul className="grid content-start gap-3 sm:grid-cols-2">
            {records.data.exercises.map((e) => (
              <li key={e.exercise.id} className="rounded-xl border bg-card p-4">
                <Link
                  href={`/workouts/exercises/${e.exercise.slug}`}
                  className="font-semibold hover:underline"
                >
                  {e.exercise.name}
                </Link>
                <dl className="mt-2 grid gap-1 text-sm">
                  {e.records.map((r) => (
                    <div key={r.record_type} className="flex justify-between gap-2">
                      <dt className="text-muted-foreground">{PR_LABELS[r.record_type]}</dt>
                      <dd className="numeric text-base">{recordValue(r)}</dd>
                    </div>
                  ))}
                </dl>
              </li>
            ))}
          </ul>
          <section aria-labelledby="timeline-heading" className="rounded-xl border bg-card p-4">
            <h2 id="timeline-heading" className="mb-2 text-2xl">
              Recently beaten
            </h2>
            {records.data.timeline.length ? (
              <ol className="grid gap-3">
                {records.data.timeline.map((r) => (
                  <li key={`${r.session_id}-${r.exercise_id}-${r.record_type}`} className="flex gap-2">
                    <Trophy className="mt-0.5 size-4 shrink-0 text-turmeric" aria-hidden />
                    <span className="text-sm">
                      <strong>{r.exercise_name}</strong> {PR_LABELS[r.record_type].toLowerCase()}:{" "}
                      {recordValue(r)}
                      <span className="block text-muted-foreground">
                        {day.format(new Date(r.achieved_at))}
                      </span>
                    </span>
                  </li>
                ))}
              </ol>
            ) : (
              <p className="text-sm text-muted-foreground">
                Beat a best from an earlier workout to see it here.
              </p>
            )}
          </section>
        </div>
      )}

      <section aria-labelledby="achievements-heading" className="mt-8">
        <h2 id="achievements-heading" className="mb-3 text-2xl">
          Achievements
        </h2>
        <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {achievements.data?.map((a) => {
            const Icon = a.unlocked_at ? (ICONS[a.icon as keyof typeof ICONS] ?? Medal) : Lock;
            return (
              <li
                key={a.code}
                // Locked state is shown by the lock icon and progress bar, not dimming (contrast).
                className="flex gap-3 rounded-xl border bg-card p-4"
              >
                <span
                  className={cn(
                    "flex size-10 shrink-0 items-center justify-center rounded-full",
                    a.unlocked_at ? "bg-turmeric-soft text-ink" : "bg-muted text-muted-foreground",
                  )}
                >
                  <Icon className="size-5" aria-hidden />
                </span>
                <span className="grid gap-1">
                  <span className="font-semibold">{a.name}</span>
                  <span className="text-sm text-muted-foreground">{a.description}</span>
                  {a.unlocked_at ? (
                    <span className="text-sm text-primary">
                      Unlocked {day.format(new Date(a.unlocked_at))}
                    </span>
                  ) : (
                    <span
                      role="progressbar"
                      aria-label={`${a.name}: ${a.progress} of ${a.threshold}`}
                      aria-valuemin={0}
                      aria-valuemax={a.threshold}
                      aria-valuenow={a.progress}
                      className="mt-1 h-1.5 overflow-hidden rounded-full bg-muted"
                    >
                      <span
                        className="block h-full rounded-full bg-primary"
                        style={{ width: `${(a.progress / a.threshold) * 100}%` }}
                      />
                    </span>
                  )}
                </span>
              </li>
            );
          })}
        </ul>
      </section>
    </>
  );
}
