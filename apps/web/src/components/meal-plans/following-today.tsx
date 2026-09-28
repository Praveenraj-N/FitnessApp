"use client";

import { Loader2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { DayMeals } from "@/components/meal-plans/day-meals";
import { FoodPickerSheet } from "@/components/scan/food-picker-sheet";
import { Button } from "@/components/ui/button";
import { errorMessage, type Schemas } from "@/lib/api/client";
import { useMealPlanActions } from "@/lib/api/premium";
import { mealLabel, type MealType } from "@/lib/meals";
import { useProgressContext } from "@/lib/use-progress-context";

type Item = Schemas["MealPlanItemOut"];

/** Today's planned meals from the plan being followed, with swap and log-to-diary. */
export function FollowingToday({ following }: { following: Schemas["FollowingOut"] }) {
  const { today } = useProgressContext();
  const actions = useMealPlanActions();
  const [swapping, setSwapping] = useState<Item | null>(null);
  const [logging, setLogging] = useState<MealType | null>(null);
  const day = following.detail.days.find((d) => d.day_index === following.today_index)!;

  async function swap(food: Schemas["FoodOut"]) {
    const item = swapping!;
    setSwapping(null);
    const serving = food.servings.find((s) => s.is_default) ?? food.servings[0];
    try {
      await actions.swap.mutateAsync({
        id: following.id,
        itemId: item.id,
        body: serving
          ? { food_id: food.id, serving_id: serving.id, quantity: 1 }
          : { food_id: food.id, quantity: item.grams },
      });
      toast.success(`Swapped ${item.food.name} for ${food.name}`);
    } catch (e) {
      toast.error(errorMessage(e));
    }
  }

  async function log(meal: MealType) {
    if (!today) return;
    setLogging(meal);
    try {
      const entries = await actions.log.mutateAsync({
        id: following.id,
        body: { day_index: day.day_index, meal_type: meal, log_date: today },
      });
      toast.success(`Added ${entries.length} foods to ${mealLabel(meal).toLowerCase()}`);
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setLogging(null);
    }
  }

  return (
    <section aria-labelledby="today-plan-heading" className="grid gap-4">
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <div>
          <h2 id="today-plan-heading" className="text-2xl">
            Today: day {day.day_index + 1} of {following.detail.plan.name}
          </h2>
          <p className="text-sm text-muted-foreground">
            Swap anything you don&apos;t have; the totals update from the food database.
          </p>
        </div>
        <Link
          href={`/meal-plans/${following.detail.plan.slug}`}
          className="text-sm font-semibold text-primary underline-offset-4 hover:underline"
        >
          See the whole week
        </Link>
      </div>
      <DayMeals
        day={day}
        onSwap={setSwapping}
        onUndoSwap={(item) =>
          actions.undoSwap
            .mutateAsync({ id: following.id, itemId: item.id })
            .catch((e) => toast.error(errorMessage(e)))
        }
        mealAction={(meal) => (
          <Button
            variant="outline"
            size="sm"
            className="mt-2"
            onClick={() => log(meal)}
            disabled={logging !== null}
          >
            {logging === meal && <Loader2 className="animate-spin" aria-hidden />}
            Log {mealLabel(meal).toLowerCase()} to diary
          </Button>
        )}
      />
      <FoodPickerSheet
        open={swapping !== null}
        onOpenChange={(open) => !open && setSwapping(null)}
        title={swapping ? `Swap ${swapping.food.name}` : "Swap food"}
        description="Pick what you'll eat instead. One serving is used; you can change it in your diary."
        onPick={swap}
      />
    </section>
  );
}
