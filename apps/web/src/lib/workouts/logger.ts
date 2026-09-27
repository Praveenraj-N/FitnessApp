"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";

import { ApiError, api, errorMessage, type Schemas, unwrap } from "@/lib/api/client";

type TrackingType = Schemas["TrackingType"];

export interface Row {
  id: string;
  exerciseId: string;
  setNumber: number;
  setType: Schemas["SetType"];
  weight: string;
  reps: string;
  duration: string; // seconds
  distance: string; // km
  done: boolean;
  status: "idle" | "saving" | "retrying";
  beats: Schemas["PRType"][];
}

interface Draft {
  rows: Row[];
  exerciseIds: string[];
  savedAt: number;
}

const DRAFT_PREFIX = "ft:workout:";
const RETRY_MS = 5000;

function readDraft(sessionId: string): Draft | null {
  try {
    const raw = localStorage.getItem(DRAFT_PREFIX + sessionId);
    return raw ? (JSON.parse(raw) as Draft) : null;
  } catch {
    return null;
  }
}

function writeDraft(sessionId: string, draft: Draft) {
  try {
    localStorage.setItem(DRAFT_PREFIX + sessionId, JSON.stringify(draft));
  } catch {
    // storage full or blocked: the server copy still exists
  }
}

export function clearDraft(sessionId: string) {
  try {
    localStorage.removeItem(DRAFT_PREFIX + sessionId);
  } catch {
    // ignore
  }
}

const str = (v: number | null | undefined) => (v === null || v === undefined ? "" : String(v));

function rowFromSet(s: Schemas["SetOut"]): Row {
  return {
    id: s.id,
    exerciseId: s.exercise_id,
    setNumber: s.set_number,
    setType: s.set_type,
    weight: str(s.weight_kg),
    reps: str(s.reps),
    duration: str(s.duration_seconds),
    distance: s.distance_m ? String(s.distance_m / 1000) : "",
    done: true,
    status: "idle",
    beats: [],
  };
}

/** Planned rows up to the target, pre-filled from the suggestion or last time's sets. */
function plannedRows(block: Schemas["SessionExercise"], existing: Row[]): Row[] {
  const target = block.target?.sets ?? (existing.length ? 0 : 1);
  const rows: Row[] = [];
  const previous = block.previous?.sets ?? [];
  for (let n = existing.length + 1; n <= target; n++) {
    const prev = previous[n - 1] ?? previous[previous.length - 1];
    rows.push({
      id: crypto.randomUUID(),
      exerciseId: block.exercise.id,
      setNumber: n,
      setType: "working",
      weight: str(block.suggestion.weight_kg ?? prev?.weight_kg),
      reps: str(prev?.reps ?? block.target?.reps_min),
      duration: str(
        prev?.duration_seconds ??
          (block.exercise.tracking_type === "duration" ? block.target?.reps_min : null),
      ),
      distance: prev?.distance_m ? String(prev.distance_m / 1000) : "",
      done: false,
      status: "idle",
      beats: [],
    });
  }
  return rows;
}

export function initialRows(session: Schemas["WorkoutSessionOut"]): {
  rows: Row[];
  exerciseIds: string[];
  pending: Row[];
} {
  const serverRows = session.exercises.flatMap((b) => b.sets.map(rowFromSet));
  const draft = readDraft(session.id);
  const serverIds = new Set(serverRows.map((r) => r.id));
  // Done rows the server doesn't have yet were logged offline: keep and resend them.
  const pending = (draft?.rows ?? []).filter((r) => r.done && !serverIds.has(r.id));
  const draftOpen = new Map((draft?.rows ?? []).filter((r) => !r.done).map((r) => [r.id, r]));

  const exerciseIds = [
    ...session.exercises.map((b) => b.exercise.id),
    ...(draft?.exerciseIds ?? []).filter((id) => !session.exercises.some((b) => b.exercise.id === id)),
  ];
  const rows: Row[] = [];
  for (const block of session.exercises) {
    const done = [...serverRows, ...pending].filter((r) => r.exerciseId === block.exercise.id);
    const open = [...draftOpen.values()].filter((r) => r.exerciseId === block.exercise.id);
    rows.push(
      ...done.map((r) => ({ ...r, status: pending.includes(r) ? ("retrying" as const) : ("idle" as const) })),
    );
    rows.push(...(open.length ? open : plannedRows(block, done)));
  }
  // Rows for exercises added offline.
  for (const r of draftOpen.values())
    if (!session.exercises.some((b) => b.exercise.id === r.exerciseId)) rows.push(r);
  return { rows, exerciseIds, pending };
}

function payload(row: Row, tracking: TrackingType): Schemas["SetUpsert"] {
  const num = (v: string) => (v.trim() === "" ? null : Number(v));
  return {
    exercise_id: row.exerciseId,
    set_number: row.setNumber,
    set_type: row.setType,
    weight_kg: tracking === "weight_reps" ? num(row.weight) : null,
    reps: tracking === "weight_reps" || tracking === "reps" ? num(row.reps) : null,
    duration_seconds: tracking === "duration" || tracking === "distance_duration" ? num(row.duration) : null,
    distance_m:
      tracking === "distance_duration" && num(row.distance) !== null ? Number(row.distance) * 1000 : null,
  };
}

/** True when the failure is worth retrying (no connection, server trouble). */
function transient(error: unknown): boolean {
  return !(error instanceof ApiError) || error.status === 0 || error.status >= 500;
}

export function useWorkoutLogger(
  session: Schemas["WorkoutSessionOut"],
  trackingOf: (exerciseId: string) => TrackingType,
  onSession?: (session: Schemas["WorkoutSessionOut"]) => void,
) {
  const init = useMemo(() => initialRows(session), [session]);
  const [rows, setRows] = useState<Row[]>(init.rows);
  const [exerciseIds, setExerciseIds] = useState<string[]>(init.exerciseIds);
  const rowsRef = useRef(rows);
  useEffect(() => {
    rowsRef.current = rows;
  }, [rows]);
  const editable = session.status === "in_progress";

  // Persist the draft on every change.
  useEffect(() => {
    if (editable) writeDraft(session.id, { rows, exerciseIds, savedAt: Date.now() });
  }, [rows, exerciseIds, session.id, editable]);

  const patchRow = useCallback((id: string, patch: Partial<Row>) => {
    setRows((current) => current.map((r) => (r.id === id ? { ...r, ...patch } : r)));
  }, []);

  const save = useCallback(
    async (row: Row): Promise<boolean> => {
      patchRow(row.id, { status: "saving" });
      try {
        const result = await unwrap(
          api.PUT("/api/v1/workouts/sessions/{session_id}/sets/{set_id}", {
            params: { path: { session_id: session.id, set_id: row.id } },
            body: payload(row, trackingOf(row.exerciseId)),
          }),
        );
        patchRow(row.id, { status: "idle", beats: result.beats });
        return true;
      } catch (error) {
        if (transient(error)) {
          patchRow(row.id, { status: "retrying" });
        } else {
          patchRow(row.id, { status: "idle", done: false });
          toast.error(errorMessage(error));
        }
        return false;
      }
    },
    [patchRow, session.id, trackingOf],
  );

  // Retry sets that failed because of the connection.
  useEffect(() => {
    if (!editable) return;
    const retry = () =>
      rowsRef.current.filter((r) => r.done && r.status === "retrying").forEach((r) => void save(r));
    retry();
    const id = window.setInterval(retry, RETRY_MS);
    window.addEventListener("online", retry);
    return () => {
      window.clearInterval(id);
      window.removeEventListener("online", retry);
    };
  }, [editable, save]);

  const toggleDone = useCallback(
    async (row: Row): Promise<boolean> => {
      if (!row.done) {
        const next = { ...row, done: true };
        patchRow(row.id, { done: true });
        return save(next);
      }
      patchRow(row.id, { done: false, beats: [] });
      try {
        await unwrap(
          api.DELETE("/api/v1/workouts/sessions/{session_id}/sets/{set_id}", {
            params: { path: { session_id: session.id, set_id: row.id } },
          }),
        );
      } catch (error) {
        if (!(error instanceof ApiError && error.status === 404)) toast.error(errorMessage(error));
      }
      return false;
    },
    [patchRow, save, session.id],
  );

  const editRow = useCallback(
    (row: Row, patch: Partial<Row>) => {
      const next = { ...row, ...patch };
      patchRow(row.id, patch);
      if (row.done) void save(next);
    },
    [patchRow, save],
  );

  const addRow = useCallback((exerciseId: string) => {
    setRows((current) => {
      const mine = current.filter((r) => r.exerciseId === exerciseId);
      const last = mine[mine.length - 1];
      const row: Row = {
        id: crypto.randomUUID(),
        exerciseId,
        setNumber: (last?.setNumber ?? 0) + 1,
        setType: "working",
        weight: last?.weight ?? "",
        reps: last?.reps ?? "",
        duration: last?.duration ?? "",
        distance: last?.distance ?? "",
        done: false,
        status: "idle",
        beats: [],
      };
      const index = current.lastIndexOf(last as Row);
      return index >= 0
        ? [...current.slice(0, index + 1), row, ...current.slice(index + 1)]
        : [...current, row];
    });
  }, []);

  const removeRow = useCallback((row: Row) => {
    setRows((current) => current.filter((r) => r.id !== row.id));
  }, []);

  const setExercises = useCallback(
    async (ids: string[], added?: Schemas["ExerciseBrief"]) => {
      const previous = exerciseIds;
      setExerciseIds(ids);
      if (added) {
        setRows((current) => [
          ...current,
          {
            id: crypto.randomUUID(),
            exerciseId: added.id,
            setNumber: 1,
            setType: "working",
            weight: "",
            reps: "",
            duration: "",
            distance: "",
            done: false,
            status: "idle",
            beats: [],
          },
        ]);
      } else {
        const kept = new Set(ids);
        setRows((current) => current.filter((r) => kept.has(r.exerciseId)));
      }
      try {
        const updated = await unwrap(
          api.PATCH("/api/v1/workouts/sessions/{session_id}", {
            params: { path: { session_id: session.id } },
            body: { exercise_ids: ids },
          }),
        );
        onSession?.(updated);
        // Now that the server knows the exercise, fill its first row from last time and the
        // suggestion. Filled in place (same row id) and only where still empty, so anything the
        // user is typing right now is never replaced.
        const block = added && updated.exercises.find((b) => b.exercise.id === added.id);
        if (block) {
          const [planned] = plannedRows(block, []);
          setRows((current) =>
            current.map((r) =>
              r.exerciseId === added.id && r.setNumber === 1 && !r.done && planned
                ? {
                    ...r,
                    weight: r.weight || planned.weight,
                    reps: r.reps || planned.reps,
                    duration: r.duration || planned.duration,
                    distance: r.distance || planned.distance,
                  }
                : r,
            ),
          );
        }
      } catch (error) {
        if (!transient(error)) {
          setExerciseIds(previous);
          toast.error(errorMessage(error));
        }
      }
    },
    [exerciseIds, session.id, onSession],
  );

  const unsaved = rows.filter((r) => r.done && r.status !== "idle").length;
  return { rows, exerciseIds, editable, unsaved, toggleDone, editRow, addRow, removeRow, setExercises };
}
