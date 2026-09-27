"use client";

import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, type Schemas, unwrap } from "./client";

export const workoutKeys = {
  all: ["workouts"] as const,
  today: ["workouts", "today"] as const,
  session: (id: string) => ["workouts", "session", id] as const,
  plans: ["workouts", "plans"] as const,
  plan: (id: string) => ["workouts", "plan", id] as const,
  templates: ["workouts", "templates"] as const,
  exercises: (params: object) => ["workouts", "exercises", params] as const,
  exercise: (slug: string) => ["workouts", "exercise", slug] as const,
  exerciseHistory: (slug: string) => ["workouts", "exercise-history", slug] as const,
  muscleGroups: ["workouts", "muscle-groups"] as const,
  history: (offset: number) => ["workouts", "history", offset] as const,
  records: ["workouts", "records"] as const,
  achievements: ["achievements"] as const,
};

export type ExerciseFilters = {
  q?: string;
  muscle?: string;
  equipment?: Schemas["Equipment"];
  difficulty?: Schemas["Difficulty"];
};

export function useToday() {
  return useQuery({ queryKey: workoutKeys.today, queryFn: () => unwrap(api.GET("/api/v1/workouts/today")) });
}

export function useWorkoutSession(id: string) {
  return useQuery({
    queryKey: workoutKeys.session(id),
    queryFn: () =>
      unwrap(api.GET("/api/v1/workouts/sessions/{session_id}", { params: { path: { session_id: id } } })),
    // The logger keeps its own local state; don't refetch under the user's fingers.
    refetchOnWindowFocus: false,
    staleTime: Infinity,
  });
}

export function usePlans() {
  return useQuery({ queryKey: workoutKeys.plans, queryFn: () => unwrap(api.GET("/api/v1/workouts/plans")) });
}

export function usePlan(id: string) {
  return useQuery({
    queryKey: workoutKeys.plan(id),
    queryFn: () => unwrap(api.GET("/api/v1/workouts/plans/{plan_id}", { params: { path: { plan_id: id } } })),
  });
}

export function useTemplates() {
  return useQuery({
    queryKey: workoutKeys.templates,
    queryFn: () => unwrap(api.GET("/api/v1/workouts/templates")),
    staleTime: 10 * 60_000,
  });
}

export function useExercises(filters: ExerciseFilters) {
  const query = Object.fromEntries(Object.entries(filters).filter(([, v]) => v)) as ExerciseFilters;
  return useQuery({
    queryKey: workoutKeys.exercises(query),
    queryFn: ({ signal }) =>
      unwrap(api.GET("/api/v1/workouts/exercises", { params: { query: { ...query, limit: 100 } }, signal })),
    placeholderData: keepPreviousData,
    staleTime: 5 * 60_000,
  });
}

export function useExercise(slug: string) {
  return useQuery({
    queryKey: workoutKeys.exercise(slug),
    queryFn: () => unwrap(api.GET("/api/v1/workouts/exercises/{slug}", { params: { path: { slug } } })),
  });
}

export function useExerciseHistory(slug: string) {
  return useQuery({
    queryKey: workoutKeys.exerciseHistory(slug),
    queryFn: () =>
      unwrap(api.GET("/api/v1/workouts/exercises/{slug}/history", { params: { path: { slug } } })),
  });
}

export function useMuscleGroups() {
  return useQuery({
    queryKey: workoutKeys.muscleGroups,
    queryFn: () => unwrap(api.GET("/api/v1/workouts/muscle-groups")),
    staleTime: Infinity,
  });
}

export function useWorkoutHistory(offset: number) {
  return useQuery({
    queryKey: workoutKeys.history(offset),
    queryFn: () => unwrap(api.GET("/api/v1/workouts/history", { params: { query: { limit: 20, offset } } })),
    placeholderData: keepPreviousData,
  });
}

export function useRecords() {
  return useQuery({
    queryKey: workoutKeys.records,
    queryFn: () => unwrap(api.GET("/api/v1/workouts/records")),
  });
}

export function useAchievements() {
  return useQuery({
    queryKey: workoutKeys.achievements,
    queryFn: () => unwrap(api.GET("/api/v1/achievements")),
  });
}

export function useInvalidateWorkouts() {
  const queryClient = useQueryClient();
  return () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: workoutKeys.all }),
      queryClient.invalidateQueries({ queryKey: workoutKeys.achievements }),
    ]);
}

export const PR_LABELS: Record<Schemas["PRType"], string> = {
  max_weight: "Heaviest weight",
  est_1rm: "Best estimated 1RM",
  max_reps: "Most reps",
  max_set_volume: "Best set volume",
  max_session_volume: "Best workout volume",
  max_duration: "Longest time",
  max_distance: "Longest distance",
};

export function recordValue(
  r: Pick<Schemas["RecordOut"], "record_type" | "value" | "weight_kg" | "reps">,
): string {
  switch (r.record_type) {
    case "max_weight":
      return `${formatKg(r.value)} kg${r.reps ? ` × ${r.reps}` : ""}`;
    case "est_1rm":
      return `${formatKg(r.value)} kg (est.)`;
    case "max_set_volume":
      return r.weight_kg && r.reps ? `${formatKg(r.weight_kg)} kg × ${r.reps}` : `${formatKg(r.value)} kg`;
    case "max_session_volume":
      return `${new Intl.NumberFormat("en-IN").format(r.value)} kg total`;
    case "max_reps":
      return `${r.value} reps`;
    case "max_duration":
      return formatDuration(r.value);
    case "max_distance":
      return `${(r.value / 1000).toFixed(2)} km`;
  }
}

export function formatKg(kg: number): string {
  return Number.isInteger(kg) ? String(kg) : kg.toFixed(1).replace(/\.0$/, "");
}

export function formatDuration(seconds: number): string {
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = Math.round(seconds % 60);
  if (h) return `${h} h ${m} min`;
  if (m) return s ? `${m} min ${s} s` : `${m} min`;
  return `${s} s`;
}

export const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
