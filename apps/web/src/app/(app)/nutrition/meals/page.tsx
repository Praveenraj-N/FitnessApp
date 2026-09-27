"use client";

import { useMutation } from "@tanstack/react-query";
import { UtensilsCrossed } from "lucide-react";
import { Suspense, useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState, ErrorState, PageSkeleton } from "@/components/states";
import { Button } from "@/components/ui/button";
import { api, errorMessage, type Schemas, unwrap } from "@/lib/api/client";
import { useInvalidateNutrition, useSavedMeals } from "@/lib/api/nutrition";
import { dayLabel } from "@/lib/dates";
import { mealLabel, MEALS, portionText, type MealType } from "@/lib/meals";
import { useDiaryContext } from "@/lib/use-diary-context";

function SavedMeals() {
  const meals = useSavedMeals();
  const { today, meal: currentMeal } = useDiaryContext();

  return (
    <>
      <PageHeader
        title="Saved meals"
        description="Meals you eat often, logged in one go. Save one from any meal in your food diary."
      />
      {meals.isPending || !today ? (
        <PageSkeleton label="Loading saved meals" />
      ) : meals.error ? (
        <ErrorState message={errorMessage(meals.error)} onRetry={() => meals.refetch()} />
      ) : meals.data.length === 0 ? (
        <section className="rounded-xl border bg-card p-5">
          <EmptyState
            icon={UtensilsCrossed}
            title="No saved meals yet"
            description="Log a meal you have often, like rice, dal and curd, then choose “Save as meal” in the diary."
            action={{ label: "Open food diary", href: "/nutrition" }}
          />
        </section>
      ) : (
        <ul className="grid gap-4 md:grid-cols-2">
          {meals.data.map((m) => (
            <SavedMealCard key={m.id} meal={m} today={today} fallbackMeal={currentMeal} />
          ))}
        </ul>
      )}
    </>
  );
}

function SavedMealCard({
  meal,
  today,
  fallbackMeal,
}: {
  meal: Schemas["SavedMealOut"];
  today: string;
  fallbackMeal: MealType;
}) {
  const invalidate = useInvalidateNutrition();
  const [target, setTarget] = useState<MealType>((meal.default_meal_type as MealType | null) ?? fallbackMeal);

  const log = useMutation({
    mutationFn: () =>
      unwrap(
        api.POST("/api/v1/nutrition/saved-meals/{meal_id}/log", {
          params: { path: { meal_id: meal.id } },
          body: { meal_type: target, log_date: today },
        }),
      ),
    onSuccess: () => {
      invalidate();
      toast.success(
        `Logged “${meal.name}” to ${mealLabel(target).toLowerCase()}, ${dayLabel(today, today).toLowerCase()}`,
      );
    },
    onError: (error) => toast.error(errorMessage(error)),
  });
  const remove = useMutation({
    mutationFn: () =>
      unwrap(
        api.DELETE("/api/v1/nutrition/saved-meals/{meal_id}", { params: { path: { meal_id: meal.id } } }),
      ),
    onSuccess: () => {
      invalidate();
      toast.success(`Deleted “${meal.name}”`);
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  return (
    <li className="grid content-start gap-3 rounded-xl border bg-card p-4">
      <div className="flex items-baseline justify-between gap-3">
        <h2 className="text-2xl">{meal.name}</h2>
        <p className="shrink-0 text-sm text-muted-foreground">
          <span className="numeric text-lg text-foreground">{Math.round(meal.totals.calories)}</span> kcal
        </p>
      </div>
      <ul className="grid gap-1 text-sm">
        {meal.items.map((item) => (
          <li key={item.id} className="flex justify-between gap-3">
            <span>
              {item.food_name}{" "}
              <span className="text-muted-foreground">
                {portionText({
                  serving_label: item.serving_label,
                  quantity: item.quantity,
                  amount_g: item.quantity,
                })}
              </span>
            </span>
            <span className="numeric">{Math.round(item.calories)}</span>
          </li>
        ))}
      </ul>
      <p className="text-sm text-muted-foreground">
        Protein {Math.round(meal.totals.protein_g)} g, carbs {Math.round(meal.totals.carbs_g)} g, fat{" "}
        {Math.round(meal.totals.fat_g)} g
      </p>
      <div className="flex flex-wrap items-center gap-2">
        <label className="sr-only" htmlFor={`meal-${meal.id}`}>
          Log to
        </label>
        <select
          id={`meal-${meal.id}`}
          value={target}
          onChange={(e) => setTarget(e.target.value as MealType)}
          className="h-10 rounded-lg border bg-surface px-2 text-sm"
        >
          {MEALS.map((m) => (
            <option key={m.value} value={m.value}>
              {m.label}
            </option>
          ))}
        </select>
        <Button onClick={() => log.mutate()} disabled={log.isPending}>
          Log today
        </Button>
        <Button
          variant="ghost"
          onClick={() => remove.mutate()}
          disabled={remove.isPending}
          className="ml-auto"
        >
          Delete
        </Button>
      </div>
    </li>
  );
}

export default function SavedMealsPage() {
  return (
    <Suspense fallback={<PageSkeleton label="Loading saved meals" />}>
      <SavedMeals />
    </Suspense>
  );
}
