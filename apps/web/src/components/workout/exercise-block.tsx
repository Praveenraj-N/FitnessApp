"use client";

import { Check, Lightbulb, Loader2, Minus, Plus, Trophy, WifiOff, X } from "lucide-react";
import Link from "next/link";

import type { Schemas } from "@/lib/api/client";
import { formatKg } from "@/lib/api/workouts";
import type { Row } from "@/lib/workouts/logger";
import { cn } from "@/lib/utils";

interface ExerciseBlockProps {
  exercise: Schemas["ExerciseBrief"];
  context: Schemas["SessionExercise"] | undefined;
  rows: Row[];
  editable: boolean;
  onToggle: (row: Row) => void;
  onEdit: (row: Row, patch: Partial<Row>) => void;
  onAddSet: () => void;
  onRemoveRow: (row: Row) => void;
  onRemoveExercise: () => void;
}

function previousText(s: Schemas["SetOut"] | undefined, tracking: Schemas["TrackingType"]): string {
  if (!s) return "–";
  if (tracking === "weight_reps") return `${formatKg(s.weight_kg ?? 0)} × ${s.reps ?? 0}`;
  if (tracking === "reps") return `${s.reps ?? 0}`;
  if (tracking === "duration") return `${s.duration_seconds ?? 0}s`;
  return `${s.distance_m ? (s.distance_m / 1000).toFixed(1) : "0"} km`;
}

const dayFormat = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", timeZone: "UTC" });

/** One exercise in the live logger: targets, last time, suggestion, and a row per set. */
export function ExerciseBlock({
  exercise,
  context,
  rows,
  editable,
  onToggle,
  onEdit,
  onAddSet,
  onRemoveRow,
  onRemoveExercise,
}: ExerciseBlockProps) {
  const tracking = exercise.tracking_type;
  const target = context?.target;
  const previous = context?.previous;
  const hasDone = rows.some((r) => r.done);
  const headingId = `ex-${exercise.id}`;

  const columns =
    tracking === "weight_reps"
      ? [
          { key: "weight" as const, label: "kg", mode: "decimal" as const },
          { key: "reps" as const, label: "Reps", mode: "numeric" as const },
        ]
      : tracking === "reps"
        ? [{ key: "reps" as const, label: "Reps", mode: "numeric" as const }]
        : tracking === "duration"
          ? [{ key: "duration" as const, label: "Sec", mode: "numeric" as const }]
          : [
              { key: "distance" as const, label: "km", mode: "decimal" as const },
              { key: "duration" as const, label: "Sec", mode: "numeric" as const },
            ];

  return (
    <section aria-labelledby={headingId} className="rounded-xl border bg-card">
      <header className="grid gap-1 border-b px-4 py-3">
        <div className="flex items-start justify-between gap-2">
          <h2 id={headingId} className="text-2xl">
            <Link href={`/workouts/exercises/${exercise.slug}`} className="hover:underline">
              {exercise.name}
            </Link>
          </h2>
          {editable && !hasDone && (
            <button
              type="button"
              onClick={onRemoveExercise}
              className="flex size-9 items-center justify-center rounded-full text-muted-foreground hover:bg-muted"
              aria-label={`Remove ${exercise.name}`}
            >
              <X className="size-4" />
            </button>
          )}
        </div>
        {target && (
          <p className="text-sm text-muted-foreground">
            Target: {target.sets} ×{" "}
            {target.reps_min === target.reps_max ? target.reps_min : `${target.reps_min}–${target.reps_max}`}
            {tracking === "duration" ? " seconds" : " reps"}, rest{" "}
            {Math.round((target.rest_seconds / 60) * 10) / 10} min
          </p>
        )}
        {previous && (
          <p className="text-sm text-muted-foreground">
            Last time ({dayFormat.format(new Date(`${previous.session_date}T00:00:00Z`))}):{" "}
            {previous.sets.map((s) => previousText(s, tracking)).join(", ")}
          </p>
        )}
        {editable && context?.suggestion && context.suggestion.kind !== "not_applicable" && (
          <p className="mt-1 flex gap-2 rounded-lg bg-turmeric-soft px-3 py-2 text-sm">
            <Lightbulb className="mt-0.5 size-4 shrink-0" aria-hidden />
            <span>{context.suggestion.message}</span>
          </p>
        )}
      </header>

      <div role="table" aria-labelledby={headingId} className="px-2 py-2">
        <div
          role="row"
          className="grid grid-cols-[2.25rem_1fr_repeat(var(--cols),minmax(0,5.5rem))_2.75rem] items-center gap-2 px-2 pb-1 text-xs font-semibold text-muted-foreground"
          style={{ "--cols": columns.length } as React.CSSProperties}
        >
          <span role="columnheader">Set</span>
          <span role="columnheader">Previous</span>
          {columns.map((c) => (
            <span role="columnheader" key={c.key} className="text-center">
              {c.label}
            </span>
          ))}
          <span role="columnheader" className="sr-only">
            Done
          </span>
        </div>
        {rows.map((row, i) => (
          <div
            role="row"
            key={row.id}
            style={{ "--cols": columns.length } as React.CSSProperties}
            className={cn(
              "grid grid-cols-[2.25rem_1fr_repeat(var(--cols),minmax(0,5.5rem))_2.75rem] items-center gap-2 rounded-lg px-2 py-1.5",
              row.done && "bg-leaf-soft",
            )}
          >
            <span role="cell" className="text-center numeric text-lg">
              {row.setType === "warmup" ? "W" : row.setNumber}
            </span>
            <span role="cell" className="flex items-center gap-1.5 text-sm text-muted-foreground">
              {previousText(previous?.sets[i], tracking)}
              {row.beats.length > 0 && (
                <span className="inline-flex items-center gap-1 rounded-full bg-turmeric px-2 py-0.5 text-xs font-semibold text-ink">
                  <Trophy className="size-3" aria-hidden /> PR
                </span>
              )}
              {row.status === "retrying" && (
                <WifiOff className="size-3.5 text-destructive" aria-label="Not saved yet, retrying" />
              )}
            </span>
            {columns.map((c) => (
              <span role="cell" key={c.key}>
                <input
                  inputMode={c.mode}
                  value={row[c.key]}
                  disabled={!editable}
                  onChange={(e) => onEdit(row, { [c.key]: e.target.value })}
                  aria-label={`Set ${row.setNumber} ${c.label}`}
                  className={cn(
                    "h-11 w-full rounded-lg border border-input bg-surface text-center numeric text-lg outline-none focus-visible:ring-3 focus-visible:ring-ring/50 disabled:border-transparent disabled:bg-transparent",
                    !row.done && "text-muted-foreground",
                  )}
                />
              </span>
            ))}
            <span role="cell" className="flex justify-center">
              {editable ? (
                <button
                  type="button"
                  onClick={() => onToggle(row)}
                  aria-pressed={row.done}
                  aria-label={row.done ? `Undo set ${row.setNumber}` : `Complete set ${row.setNumber}`}
                  className={cn(
                    "flex size-11 items-center justify-center rounded-lg border-2 transition-colors",
                    row.done
                      ? "border-primary bg-primary text-primary-foreground"
                      : "border-input hover:border-primary",
                  )}
                >
                  {row.status === "saving" ? (
                    <Loader2 className="size-5 animate-spin" />
                  ) : (
                    <Check className="size-5" />
                  )}
                </button>
              ) : (
                row.done && <Check className="size-5 text-primary" aria-label="Done" />
              )}
            </span>
          </div>
        ))}
      </div>

      {editable && (
        <footer className="flex items-center gap-2 border-t px-3 py-2">
          <button
            type="button"
            onClick={onAddSet}
            className="inline-flex h-9 items-center gap-1.5 rounded-md px-2 text-sm font-semibold text-primary hover:bg-muted"
          >
            <Plus className="size-4" aria-hidden /> Add set
          </button>
          {rows.length > 0 && !rows[rows.length - 1].done && (
            <button
              type="button"
              onClick={() => onRemoveRow(rows[rows.length - 1])}
              className="inline-flex h-9 items-center gap-1.5 rounded-md px-2 text-sm text-muted-foreground hover:bg-muted"
            >
              <Minus className="size-4" aria-hidden /> Remove last set
            </button>
          )}
        </footer>
      )}
    </section>
  );
}
