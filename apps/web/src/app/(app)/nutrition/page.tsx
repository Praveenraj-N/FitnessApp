"use client";

import { useMutation } from "@tanstack/react-query";
import { BookmarkPlus, ChevronLeft, ChevronRight, Copy, Flame, Plus } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Suspense, useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { LogFoodSheet } from "@/components/nutrition/log-food-sheet";
import { NutritionSummary } from "@/components/nutrition/nutrition-summary";
import { ErrorState, PageSkeleton } from "@/components/states";
import { Button, buttonVariants } from "@/components/ui/button";
import { api, errorMessage, type Schemas, unwrap } from "@/lib/api/client";
import { useDiary, useInvalidateNutrition } from "@/lib/api/nutrition";
import { addDays, dayLabel } from "@/lib/dates";
import { mealLabel, portionText, type MealType } from "@/lib/meals";
import { useDiaryContext } from "@/lib/use-diary-context";
import { cn } from "@/lib/utils";

function Diary() {
  const router = useRouter();
  const { today, date } = useDiaryContext();
  const diary = useDiary(date);
  const previous = useDiary(date ? addDays(date, -1) : null);
  const [editing, setEditing] = useState<Schemas["FoodLogOut"] | null>(null);

  if (!date || !today) return <PageSkeleton label="Loading your diary" />;
  const go = (d: string) =>
    router.replace(d === today ? "/nutrition" : `/nutrition?date=${d}`, { scroll: false });

  return (
    <>
      <PageHeader
        title="Food diary"
        actions={
          <nav aria-label="Choose day" className="flex items-center gap-1">
            <Button
              variant="outline"
              size="icon"
              onClick={() => go(addDays(date, -1))}
              aria-label="Previous day"
            >
              <ChevronLeft />
            </Button>
            <label className="relative">
              <span className="sr-only">Date</span>
              <input
                type="date"
                value={date}
                max={addDays(today, 7)}
                onChange={(e) => e.target.value && go(e.target.value)}
                className="h-10 rounded-lg border bg-surface px-3 text-sm"
              />
            </label>
            <Button
              variant="outline"
              size="icon"
              onClick={() => go(addDays(date, 1))}
              aria-label="Next day"
              disabled={date >= addDays(today, 7)}
            >
              <ChevronRight />
            </Button>
            {date !== today && (
              <Button variant="ghost" onClick={() => go(today)}>
                Today
              </Button>
            )}
          </nav>
        }
      />
      <p className="-mt-4 mb-6 font-semibold md:-mt-6">{dayLabel(date, today)}</p>

      {diary.isPending ? (
        <PageSkeleton label="Loading your diary" />
      ) : diary.error ? (
        <ErrorState message={errorMessage(diary.error)} onRetry={() => diary.refetch()} />
      ) : (
        <div className="grid gap-6">
          <NutritionSummary
            totals={diary.data.totals}
            targets={diary.data.targets}
            showMicros
            footer={
              diary.data.logging_streak > 0 ? (
                <p className="flex items-center gap-2 text-sm">
                  <Flame className="size-4 text-turmeric" aria-hidden />
                  {diary.data.logging_streak} day logging streak
                </p>
              ) : null
            }
          />
          {diary.data.meals.map((meal) => (
            <MealSection
              key={meal.meal_type}
              meal={meal}
              date={date}
              previousDay={previous.data?.meals.find((m) => m.meal_type === meal.meal_type) ?? null}
              onEdit={setEditing}
            />
          ))}
          <p className="text-sm text-muted-foreground">
            Nutrition values are estimates based on the food database and the portions you enter.
          </p>
        </div>
      )}

      <LogFoodSheet
        target={editing ? { kind: "edit", entry: editing } : null}
        onOpenChange={(open) => !open && setEditing(null)}
      />
    </>
  );
}

function MealSection({
  meal,
  date,
  previousDay,
  onEdit,
}: {
  meal: Schemas["MealGroup"];
  date: string;
  previousDay: Schemas["MealGroup"] | null;
  onEdit: (entry: Schemas["FoodLogOut"]) => void;
}) {
  const invalidate = useInvalidateNutrition();
  const label = mealLabel(meal.meal_type as MealType);
  const empty = meal.entries.length === 0;

  const copy = useMutation({
    mutationFn: () =>
      unwrap(
        api.POST("/api/v1/nutrition/logs/copy", {
          body: { from_date: addDays(date, -1), to_date: date, meal_type: meal.meal_type },
        }),
      ),
    onSuccess: (entries) => {
      invalidate();
      toast.success(`Added ${entries.length} ${entries.length === 1 ? "item" : "items"} from the day before`);
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  const save = useMutation({
    mutationFn: (name: string) =>
      unwrap(
        api.POST("/api/v1/nutrition/saved-meals/from-diary", {
          body: { name, log_date: date, meal_type: meal.meal_type },
        }),
      ),
    onSuccess: (saved) => {
      invalidate();
      setNaming(null);
      toast.success(`Saved “${saved.name}”. Find it under Saved meals.`);
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  const [naming, setNaming] = useState<string | null>(null);
  const suggestedName = meal.entries
    .map((e) => e.food_name)
    .slice(0, 3)
    .join(", ")
    .slice(0, 80);

  return (
    <section aria-labelledby={`meal-${meal.meal_type}`} className="rounded-xl border bg-card">
      <header className="flex items-center justify-between gap-3 border-b px-4 py-3">
        <h2 id={`meal-${meal.meal_type}`} className="text-2xl">
          {label}
        </h2>
        <p className="text-sm text-muted-foreground">
          <span className="numeric text-lg text-foreground">{Math.round(meal.totals.calories)}</span> kcal
        </p>
      </header>

      {empty ? (
        <p className="px-4 py-4 text-sm text-muted-foreground">Nothing logged for {label.toLowerCase()}.</p>
      ) : (
        <ul className="divide-y">
          {meal.entries.map((entry) => (
            <li key={entry.id}>
              <button
                type="button"
                onClick={() => onEdit(entry)}
                className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left hover:bg-muted/60"
              >
                <span className="grid">
                  <span className="font-semibold">{entry.food_name}</span>
                  <span className="text-sm text-muted-foreground">
                    {portionText(entry) || "Quick add"}. P {Math.round(entry.protein_g)} g, C{" "}
                    {Math.round(entry.carbs_g)} g, F {Math.round(entry.fat_g)} g
                  </span>
                </span>
                <span className="shrink-0 numeric text-lg">{Math.round(entry.calories)}</span>
              </button>
            </li>
          ))}
        </ul>
      )}

      <footer className="flex flex-wrap gap-2 border-t px-3 py-2">
        <Link
          href={`/nutrition/add?meal=${meal.meal_type}&date=${date}`}
          className={cn(buttonVariants({ variant: "ghost", size: "sm" }), "text-primary")}
        >
          <Plus aria-hidden /> Add food
        </Link>
        {empty && previousDay && previousDay.entries.length > 0 && (
          <Button variant="ghost" size="sm" onClick={() => copy.mutate()} disabled={copy.isPending}>
            <Copy aria-hidden /> Repeat the day before ({Math.round(previousDay.totals.calories)} kcal)
          </Button>
        )}
        {meal.entries.some((e) => e.food_id) && naming === null && (
          <Button variant="ghost" size="sm" onClick={() => setNaming(suggestedName)}>
            <BookmarkPlus aria-hidden /> Save as meal
          </Button>
        )}
      </footer>
      {naming !== null && (
        <form
          className="flex flex-wrap items-end gap-2 border-t px-4 py-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (naming.trim()) save.mutate(naming.trim());
          }}
        >
          <label className="grid flex-1 gap-1 text-sm font-semibold">
            Meal name
            <input
              autoFocus
              value={naming}
              maxLength={80}
              onChange={(e) => setNaming(e.target.value)}
              className="h-10 rounded-lg border border-input bg-surface px-3 text-base font-normal"
            />
          </label>
          <Button type="submit" disabled={save.isPending || !naming.trim()}>
            Save meal
          </Button>
          <Button type="button" variant="ghost" onClick={() => setNaming(null)}>
            Cancel
          </Button>
        </form>
      )}
    </section>
  );
}

export default function NutritionDiaryPage() {
  return (
    <Suspense fallback={<PageSkeleton label="Loading your diary" />}>
      <Diary />
    </Suspense>
  );
}
