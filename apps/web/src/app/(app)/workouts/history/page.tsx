"use client";

import { History, Trophy } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState, ErrorState, PageSkeleton } from "@/components/states";
import { Button } from "@/components/ui/button";
import { errorMessage } from "@/lib/api/client";
import { formatDuration, useWorkoutHistory } from "@/lib/api/workouts";

const day = new Intl.DateTimeFormat("en-IN", {
  weekday: "short",
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "UTC",
});
const nf = new Intl.NumberFormat("en-IN");

export default function WorkoutHistoryPage() {
  const [offset, setOffset] = useState(0);
  const history = useWorkoutHistory(offset);

  return (
    <>
      <PageHeader title="Workout history" description="Every workout you've finished, newest first." />
      {history.isPending ? (
        <PageSkeleton label="Loading your training history" />
      ) : history.error ? (
        <ErrorState message={errorMessage(history.error)} onRetry={() => history.refetch()} />
      ) : history.data.total === 0 ? (
        <section className="rounded-xl border bg-card p-5">
          <EmptyState
            icon={History}
            title="No workouts yet"
            description="Complete your first workout to start tracking your progress."
            action={{ label: "Today's workout", href: "/workouts/today" }}
          />
        </section>
      ) : (
        <>
          <ul className="divide-y rounded-xl border bg-card">
            {history.data.items.map((s) => (
              <li key={s.id}>
                <Link href={`/workouts/session/${s.id}`} className="grid gap-1 px-4 py-3 hover:bg-muted/60">
                  <span className="flex flex-wrap items-baseline justify-between gap-2">
                    <span className="font-semibold">{s.name}</span>
                    <span className="text-sm text-muted-foreground">
                      {day.format(new Date(`${s.session_date}T00:00:00Z`))}
                    </span>
                  </span>
                  <span className="text-sm text-muted-foreground">{s.exercise_names.join(", ")}</span>
                  <span className="flex flex-wrap gap-x-4 text-sm">
                    <span>
                      <span className="numeric text-base">{s.sets_count}</span> sets
                    </span>
                    {s.total_volume_kg ? (
                      <span>
                        <span className="numeric text-base">{nf.format(s.total_volume_kg)}</span> kg volume
                      </span>
                    ) : null}
                    {s.duration_seconds ? <span>{formatDuration(s.duration_seconds)}</span> : null}
                    {s.records_count > 0 && (
                      <span className="flex items-center gap-1 font-semibold">
                        <Trophy className="size-4 text-turmeric" aria-hidden /> {s.records_count}{" "}
                        {s.records_count === 1 ? "record" : "records"}
                      </span>
                    )}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
          <div className="mt-4 flex gap-2">
            <Button
              variant="outline"
              disabled={offset === 0}
              onClick={() => setOffset((o) => Math.max(0, o - 20))}
            >
              Newer
            </Button>
            <Button
              variant="outline"
              disabled={offset + 20 >= history.data.total}
              onClick={() => setOffset((o) => o + 20)}
            >
              Older
            </Button>
          </div>
        </>
      )}
    </>
  );
}
