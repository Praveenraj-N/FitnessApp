"use client";

import { useQueryClient } from "@tanstack/react-query";
import { Dumbbell, Medal, Plus, Trophy } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { toast } from "sonner";

import { ErrorState, PageSkeleton } from "@/components/states";
import { Button, buttonVariants } from "@/components/ui/button";
import { ExerciseBlock } from "@/components/workout/exercise-block";
import { ExercisePicker } from "@/components/workout/exercise-picker";
import { RestTimerBar } from "@/components/workout/rest-timer-bar";
import { api, errorMessage, type Schemas, unwrap } from "@/lib/api/client";
import {
  formatDuration,
  PR_LABELS,
  recordValue,
  useInvalidateWorkouts,
  useWorkoutSession,
  workoutKeys,
} from "@/lib/api/workouts";
import { clearDraft, useWorkoutLogger, type Row } from "@/lib/workouts/logger";
import { useRestTimer } from "@/lib/workouts/rest-timer";
import { cn } from "@/lib/utils";

const nf = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 });

export default function WorkoutSessionPage() {
  const { id } = useParams<{ id: string }>();
  const session = useWorkoutSession(id);

  if (session.isPending) return <PageSkeleton label="Loading your workout" />;
  if (session.error)
    return <ErrorState message={errorMessage(session.error)} onRetry={() => session.refetch()} />;
  return <Logger key={session.data.id} session={session.data} />;
}

function Elapsed({ since }: { since: string }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(t);
  }, []);
  const seconds = Math.max(0, Math.floor((now - new Date(since).getTime()) / 1000));
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = seconds % 60;
  return (
    <span className="numeric text-lg" aria-label={`Elapsed ${formatDuration(seconds)}`}>
      {h ? `${h}:` : ""}
      {String(m).padStart(h ? 2 : 1, "0")}:{String(s).padStart(2, "0")}
    </span>
  );
}

function Logger({ session }: { session: Schemas["WorkoutSessionOut"] }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const invalidate = useInvalidateWorkouts();
  const [known, setKnown] = useState<Record<string, Schemas["ExerciseBrief"]>>(() =>
    Object.fromEntries(session.exercises.map((b) => [b.exercise.id, b.exercise])),
  );
  const contexts = useMemo(
    () => Object.fromEntries(session.exercises.map((b) => [b.exercise.id, b])),
    [session.exercises],
  );
  const trackingOf = useCallback(
    (exerciseId: string) => known[exerciseId]?.tracking_type ?? "weight_reps",
    [known],
  );
  const logger = useWorkoutLogger(session, trackingOf, (updated) =>
    queryClient.setQueryData(workoutKeys.session(session.id), updated),
  );
  const timer = useRestTimer();
  const [picking, setPicking] = useState(false);
  const [finishing, setFinishing] = useState(false);
  const [completion, setCompletion] = useState<Schemas["CompletionOut"] | null>(null);

  // Don't lose sets that haven't reached the server yet.
  useEffect(() => {
    if (!logger.unsaved) return;
    const warn = (e: BeforeUnloadEvent) => {
      e.preventDefault();
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [logger.unsaved]);

  function toggle(row: Row) {
    if (!row.done) {
      const missing = missingField(row, trackingOf(row.exerciseId));
      if (missing) {
        toast.error(missing.message);
        document
          .querySelector<HTMLInputElement>(`[aria-label="Set ${row.setNumber} ${missing.label}"]`)
          ?.focus();
        return;
      }
      // Start resting as soon as a set is ticked; saving happens in the background.
      timer.start(contexts[row.exerciseId]?.target?.rest_seconds ?? 90);
    }
    void logger.toggleDone(row);
  }

  async function finish() {
    if (logger.unsaved) {
      toast.error("Some sets haven't saved yet. Check your connection and try again in a moment.");
      return;
    }
    if (!logger.rows.some((r) => r.done)) {
      toast.error("Complete at least one set, or discard this workout.");
      return;
    }
    setFinishing(true);
    try {
      const result = await unwrap(
        api.POST("/api/v1/workouts/sessions/{session_id}/complete", {
          params: { path: { session_id: session.id } },
        }),
      );
      clearDraft(session.id);
      timer.stop();
      queryClient.setQueryData(workoutKeys.session(session.id), result.session);
      void invalidate();
      setCompletion(result);
      window.scrollTo({ top: 0 });
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setFinishing(false);
    }
  }

  async function discard() {
    const message =
      session.status === "completed"
        ? "Delete this workout and any records it set? This can't be undone."
        : "Discard this workout? Logged sets will be deleted.";
    if (!window.confirm(message)) return;
    try {
      await unwrap(
        api.DELETE("/api/v1/workouts/sessions/{session_id}", {
          params: { path: { session_id: session.id } },
        }),
      );
      clearDraft(session.id);
      await invalidate();
      router.replace(session.status === "completed" ? "/workouts/history" : "/workouts/today");
    } catch (error) {
      toast.error(errorMessage(error));
    }
  }

  const editable = logger.editable && !completion;
  const doneSets = logger.rows.filter((r) => r.done).length;

  return (
    <div className="grid gap-5 pb-20">
      <header className="sticky top-14 z-20 -mx-4 flex items-center justify-between gap-3 border-b bg-background/95 px-4 py-3 backdrop-blur md:top-0 md:-mx-8 md:px-8">
        <div className="min-w-0">
          <h1 className="truncate text-3xl">{session.name}</h1>
          <p className="text-sm text-muted-foreground">
            {editable ? (
              <>
                <Elapsed since={session.started_at} /> elapsed, {doneSets} {doneSets === 1 ? "set" : "sets"}{" "}
                done
              </>
            ) : (
              `${new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeZone: "UTC" }).format(new Date(`${session.session_date}T00:00:00Z`))}${session.duration_seconds ? `, ${formatDuration(session.duration_seconds)}` : ""}`
            )}
          </p>
        </div>
        {editable && (
          <Button size="lg" onClick={finish} disabled={finishing} aria-busy={finishing}>
            {finishing ? "Finishing…" : "Finish"}
          </Button>
        )}
      </header>

      {completion && <CompletionSummary completion={completion} />}
      {!editable && !completion && session.status === "completed" && <SessionTotals session={session} />}

      {logger.exerciseIds.length === 0 && editable && (
        <section className="rounded-xl border border-dashed p-6 text-center">
          <Dumbbell className="mx-auto mb-2 size-8 text-muted-foreground" aria-hidden />
          <p className="font-semibold">Add your first exercise</p>
          <p className="text-sm text-muted-foreground">
            Pick exercises as you go; your sets save as you tick them off.
          </p>
        </section>
      )}

      {logger.exerciseIds.map((exerciseId) => {
        const exercise = known[exerciseId];
        if (!exercise) return null;
        return (
          <ExerciseBlock
            key={exerciseId}
            exercise={exercise}
            context={contexts[exerciseId]}
            rows={logger.rows.filter((r) => r.exerciseId === exerciseId)}
            editable={editable}
            onToggle={toggle}
            onEdit={logger.editRow}
            onAddSet={() => logger.addRow(exerciseId)}
            onRemoveRow={logger.removeRow}
            onRemoveExercise={() =>
              void logger.setExercises(logger.exerciseIds.filter((x) => x !== exerciseId))
            }
          />
        );
      })}

      {editable && (
        <Button variant="outline" size="lg" onClick={() => setPicking(true)}>
          <Plus aria-hidden /> Add exercise
        </Button>
      )}

      <div className="flex flex-wrap gap-3">
        {!editable && (
          <Link href="/workouts/history" className={buttonVariants({ variant: "outline" })}>
            All workouts
          </Link>
        )}
        <Button variant="ghost" className="text-destructive" onClick={discard}>
          {session.status === "completed" ? "Delete workout" : "Discard workout"}
        </Button>
      </div>

      <ExercisePicker
        open={picking}
        onOpenChange={setPicking}
        exclude={logger.exerciseIds}
        onPick={(exercise) => {
          setPicking(false);
          setKnown((k) => ({ ...k, [exercise.id]: exercise }));
          void logger.setExercises([...logger.exerciseIds, exercise.id], exercise);
        }}
      />
      {editable && (
        <RestTimerBar
          running={timer.running}
          done={timer.done}
          remaining={timer.remaining}
          total={timer.total}
          onAdjust={timer.adjust}
          onStop={timer.stop}
        />
      )}
    </div>
  );
}

function SessionTotals({ session }: { session: Schemas["WorkoutSessionOut"] }) {
  const sets = session.exercises.reduce((n, e) => n + e.sets.length, 0);
  return (
    <section
      aria-label="Workout totals"
      className="grid gap-4 rounded-2xl bg-leaf p-5 text-primary-foreground dark:bg-leaf-soft dark:text-foreground"
    >
      <dl className="grid grid-cols-3 gap-3">
        <Stat label="Volume" value={`${nf.format(session.total_volume_kg ?? 0)} kg`} />
        <Stat label="Sets" value={String(sets)} />
        <Stat
          label="Time"
          value={session.duration_seconds ? formatDuration(session.duration_seconds) : "–"}
        />
      </dl>
      {session.records.length > 0 && <RecordList records={session.records} />}
    </section>
  );
}

function CompletionSummary({ completion }: { completion: Schemas["CompletionOut"] }) {
  const s = completion.session;
  return (
    <section
      aria-labelledby="done-heading"
      className="grid gap-4 rounded-2xl bg-leaf p-5 text-primary-foreground md:p-6 dark:bg-leaf-soft dark:text-foreground"
    >
      <h2 id="done-heading" className="text-3xl">
        Workout done
      </h2>
      <dl className="grid grid-cols-3 gap-3">
        <Stat label="Volume" value={`${nf.format(s.total_volume_kg ?? 0)} kg`} />
        <Stat label="Sets" value={String(completion.sets_count)} />
        <Stat label="Time" value={s.duration_seconds ? formatDuration(s.duration_seconds) : "–"} />
      </dl>
      {completion.new_records.length > 0 ? (
        <RecordList records={completion.new_records} />
      ) : (
        <p className="opacity-90">No new records this time. Consistency is what builds them.</p>
      )}
      {completion.achievements.map((a) => (
        <p key={a.code} className="flex items-center gap-2 rounded-lg bg-white/10 px-3 py-2">
          <Medal className="size-5 text-turmeric" aria-hidden /> Achievement unlocked:{" "}
          <strong>{a.name}</strong>
        </p>
      ))}
      <div className="flex flex-wrap gap-2">
        <Link
          href="/workouts/today"
          className={cn(
            buttonVariants({ size: "lg" }),
            "bg-white text-leaf hover:bg-white/90 dark:bg-leaf dark:text-primary-foreground",
          )}
        >
          Done
        </Link>
        <Link
          href="/workouts/records"
          className={cn(buttonVariants({ size: "lg", variant: "ghost" }), "text-inherit hover:bg-white/10")}
        >
          See all records
        </Link>
      </div>
    </section>
  );
}

function RecordList({ records }: { records: Schemas["RecordOut"][] }) {
  return (
    <ul className="grid gap-2" aria-label="New personal records">
      {records.map((r) => (
        <li
          key={`${r.exercise_id}-${r.record_type}`}
          className="flex items-start gap-2 rounded-lg bg-white/10 px-3 py-2"
        >
          <Trophy className="mt-0.5 size-5 shrink-0 text-turmeric" aria-hidden />
          <span>
            <strong>New personal record: {r.exercise_name}</strong>
            <br />
            <span className="text-sm opacity-90">
              {PR_LABELS[r.record_type]}: {recordValue(r)}
              {r.previous_value !== null &&
                ` (was ${recordValue({ ...r, value: r.previous_value, weight_kg: null, reps: null })})`}
            </span>
          </span>
        </li>
      ))}
    </ul>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-sm opacity-80">{label}</dt>
      <dd className="numeric text-2xl">{value}</dd>
    </div>
  );
}

/** What's missing before a set can be ticked off (matches the API's rules), or null. */
function missingField(
  row: Row,
  tracking: Schemas["TrackingType"],
): { label: string; message: string } | null {
  const positive = (v: string) => v.trim() !== "" && Number(v) > 0;
  switch (tracking) {
    case "weight_reps":
      if (row.weight.trim() === "" || Number.isNaN(Number(row.weight)))
        return { label: "kg", message: "Enter the weight for this set (0 for bodyweight)." };
      if (!positive(row.reps)) return { label: "Reps", message: "Enter the reps for this set." };
      return null;
    case "reps":
      return positive(row.reps) ? null : { label: "Reps", message: "Enter the reps for this set." };
    case "duration":
      return positive(row.duration) ? null : { label: "Sec", message: "Enter how many seconds." };
    case "distance_duration":
      return positive(row.distance) || positive(row.duration)
        ? null
        : { label: "km", message: "Enter a distance or a time." };
  }
}
