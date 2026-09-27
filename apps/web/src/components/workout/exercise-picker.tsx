"use client";

import { Search } from "lucide-react";
import { useState } from "react";

import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import type { Schemas } from "@/lib/api/client";
import { useDebouncedValue } from "@/lib/api/nutrition";
import { useExercises, useMuscleGroups } from "@/lib/api/workouts";
import { cn } from "@/lib/utils";

interface ExercisePickerProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onPick: (exercise: Schemas["ExerciseOut"]) => void;
  exclude?: string[];
  title?: string;
}

export function ExercisePicker({
  open,
  onOpenChange,
  onPick,
  exclude = [],
  title = "Add an exercise",
}: ExercisePickerProps) {
  const [q, setQ] = useState("");
  const [muscle, setMuscle] = useState<string | undefined>();
  const debounced = useDebouncedValue(q);
  const exercises = useExercises({ q: debounced || undefined, muscle });
  const groups = useMuscleGroups();

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="bottom" className="mx-auto h-[85dvh] w-full max-w-lg rounded-t-2xl">
        <SheetHeader>
          <SheetTitle className="font-heading text-2xl">{title}</SheetTitle>
          <SheetDescription>Search by name or filter by muscle.</SheetDescription>
        </SheetHeader>
        <div className="grid gap-3 px-4">
          <div className="relative">
            <Search
              className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground"
              aria-hidden
            />
            <input
              type="search"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="e.g. squat, curl, lat pulldown"
              aria-label="Search exercises"
              className="h-11 w-full rounded-lg border border-input bg-surface pr-3 pl-9 text-base outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
            />
          </div>
          <div className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1" role="group" aria-label="Muscle group">
            {[{ slug: undefined, name: "All" }, ...(groups.data ?? [])].map((g) => (
              <button
                key={g.slug ?? "all"}
                type="button"
                aria-pressed={muscle === g.slug}
                onClick={() => setMuscle(g.slug)}
                className={cn(
                  "shrink-0 rounded-full border px-3 py-1.5 text-sm whitespace-nowrap",
                  muscle === g.slug ? "border-primary bg-primary text-primary-foreground" : "bg-surface",
                )}
              >
                {g.name}
              </button>
            ))}
          </div>
        </div>
        <ul
          className="flex-1 divide-y overflow-y-auto border-t"
          aria-label="Exercises"
          aria-busy={exercises.isFetching}
        >
          {exercises.data?.items
            .filter((e) => !exclude.includes(e.id))
            .map((e) => (
              <li key={e.id}>
                <button
                  type="button"
                  onClick={() => onPick(e)}
                  className="flex w-full flex-col items-start px-4 py-3 text-left hover:bg-muted/60"
                >
                  <span className="font-semibold">{e.name}</span>
                  <span className="text-sm text-muted-foreground capitalize">
                    {e.primary_muscle.name}, {e.equipment.replaceAll("_", " ")}
                  </span>
                </button>
              </li>
            ))}
          {exercises.data && exercises.data.items.length === 0 && (
            <li className="px-4 py-6 text-sm text-muted-foreground">
              No exercises match. Try a simpler name.
            </li>
          )}
        </ul>
      </SheetContent>
    </Sheet>
  );
}
