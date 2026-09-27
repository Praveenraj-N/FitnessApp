"use client";

import { Search } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState, ErrorState, PageSkeleton } from "@/components/states";
import type { Schemas } from "@/lib/api/client";
import { useDebouncedValue } from "@/lib/api/nutrition";
import { useExercises, useMuscleGroups } from "@/lib/api/workouts";
import { cn } from "@/lib/utils";

const EQUIPMENT: { value: Schemas["Equipment"]; label: string }[] = [
  { value: "barbell", label: "Barbell" },
  { value: "dumbbell", label: "Dumbbell" },
  { value: "machine", label: "Machine" },
  { value: "cable", label: "Cable" },
  { value: "bodyweight", label: "Bodyweight" },
  { value: "kettlebell", label: "Kettlebell" },
  { value: "cardio_machine", label: "Cardio machine" },
];

export default function ExerciseLibraryPage() {
  const [q, setQ] = useState("");
  const [muscle, setMuscle] = useState("");
  const [equipment, setEquipment] = useState<Schemas["Equipment"] | "">("");
  const debounced = useDebouncedValue(q);
  const groups = useMuscleGroups();
  const exercises = useExercises({
    q: debounced || undefined,
    muscle: muscle || undefined,
    equipment: equipment || undefined,
  });

  return (
    <>
      <PageHeader
        title="Exercise library"
        description="How to do each exercise safely, and your history with it."
      />
      <div className="mb-5 grid gap-3 sm:grid-cols-[1fr_auto_auto]">
        <div className="relative">
          <Search
            className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground"
            aria-hidden
          />
          <input
            type="search"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search exercises"
            aria-label="Search exercises"
            className="h-11 w-full rounded-lg border border-input bg-surface pr-3 pl-9 text-base outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
          />
        </div>
        <select
          aria-label="Muscle group"
          value={muscle}
          onChange={(e) => setMuscle(e.target.value)}
          className="h-11 rounded-lg border border-input bg-surface px-3"
        >
          <option value="">All muscles</option>
          {groups.data?.map((g) => (
            <option key={g.slug} value={g.slug}>
              {g.name}
            </option>
          ))}
        </select>
        <select
          aria-label="Equipment"
          value={equipment}
          onChange={(e) => setEquipment(e.target.value as Schemas["Equipment"] | "")}
          className="h-11 rounded-lg border border-input bg-surface px-3"
        >
          <option value="">All equipment</option>
          {EQUIPMENT.map((e) => (
            <option key={e.value} value={e.value}>
              {e.label}
            </option>
          ))}
        </select>
      </div>

      {exercises.isPending ? (
        <PageSkeleton label="Loading exercises" />
      ) : exercises.error ? (
        <ErrorState message="The exercise library didn't load." onRetry={() => exercises.refetch()} />
      ) : exercises.data.items.length === 0 ? (
        <EmptyState title="No exercises match" description="Try a different name or clear the filters." />
      ) : (
        <ul
          className={cn("grid gap-2 sm:grid-cols-2", exercises.isFetching && "opacity-70")}
          aria-busy={exercises.isFetching}
        >
          {exercises.data.items.map((e) => (
            <li key={e.id}>
              <Link
                href={`/workouts/exercises/${e.slug}`}
                className="hover:border-steel-strong grid h-full gap-0.5 rounded-xl border bg-card p-4"
              >
                <span className="font-semibold">
                  {e.name}
                  {e.is_custom && (
                    <span className="ml-2 text-xs font-normal text-muted-foreground">Custom</span>
                  )}
                </span>
                <span className="text-sm text-muted-foreground capitalize">
                  {e.primary_muscle.name}, {e.equipment.replaceAll("_", " ")}, {e.difficulty}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
