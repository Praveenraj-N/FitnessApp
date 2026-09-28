"use client";

import { ArrowLeftRight, Undo2 } from "lucide-react";
import type { ReactNode } from "react";

import { Button } from "@/components/ui/button";
import type { Schemas } from "@/lib/api/client";
import { mealLabel, type MealType } from "@/lib/meals";

type Day = Schemas["MealPlanDayOut"];
type Item = Schemas["MealPlanItemOut"];
const ORDER: MealType[] = ["breakfast", "lunch", "snack", "dinner"];
const nf = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 });

function portion(item: Item): string {
  if (item.serving_label) {
    if (item.quantity === 1) return item.serving_label;
    const qty = Number.isInteger(item.quantity) ? item.quantity : item.quantity.toFixed(1);
    // "2 × paratha" rather than "2 × 1 paratha".
    return `${qty} × ${item.serving_label.replace(/^1 /, "")}`;
  }
  return `${nf.format(item.grams)} g`;
}

interface DayMealsProps {
  day: Day;
  /** Extra controls under each meal's heading (e.g. "Log to diary"). */
  mealAction?: (meal: MealType, items: Item[]) => ReactNode;
  onSwap?: (item: Item) => void;
  onUndoSwap?: (item: Item) => void;
}

export function DayMeals({ day, mealAction, onSwap, onUndoSwap }: DayMealsProps) {
  return (
    <div className="grid gap-4">
      {ORDER.map((meal) => {
        const items = day.items.filter((i) => i.meal_type === meal);
        if (!items.length) return null;
        const kcal = items.reduce((n, i) => n + i.calories, 0);
        return (
          <section key={meal} aria-label={mealLabel(meal)} className="rounded-xl border bg-card p-4">
            <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
              <h3 className="text-xl">{mealLabel(meal)}</h3>
              <span className="text-sm text-muted-foreground">
                <span className="numeric text-base text-foreground">{nf.format(kcal)}</span> kcal
              </span>
            </div>
            <ul className="divide-y">
              {items.map((item) => (
                <li key={item.id} className="flex items-center justify-between gap-3 py-2">
                  <span className="min-w-0">
                    <span className="font-semibold">{item.food.name}</span>{" "}
                    <span className="text-sm text-muted-foreground">{portion(item)}</span>
                    {item.swapped_from && (
                      <span className="block text-sm text-muted-foreground">
                        Swapped for {item.swapped_from}
                      </span>
                    )}
                  </span>
                  <span className="flex shrink-0 items-center gap-1">
                    <span className="text-sm text-muted-foreground">
                      <span className="numeric text-base text-foreground">{nf.format(item.calories)}</span>{" "}
                      kcal, {nf.format(item.protein_g)} g protein
                    </span>
                    {onUndoSwap && item.swapped_from && (
                      <Button
                        variant="ghost"
                        size="icon-sm"
                        aria-label={`Undo swap of ${item.swapped_from}`}
                        onClick={() => onUndoSwap(item)}
                      >
                        <Undo2 aria-hidden />
                      </Button>
                    )}
                    {onSwap && (
                      <Button
                        variant="ghost"
                        size="icon-sm"
                        aria-label={`Swap ${item.food.name}`}
                        onClick={() => onSwap(item)}
                      >
                        <ArrowLeftRight aria-hidden />
                      </Button>
                    )}
                  </span>
                </li>
              ))}
            </ul>
            {mealAction?.(meal, items)}
          </section>
        );
      })}
      <p className="text-sm text-muted-foreground">
        Day total: <span className="numeric text-base text-foreground">{nf.format(day.totals.calories)}</span>{" "}
        kcal, {nf.format(day.totals.protein_g)} g protein, {nf.format(day.totals.carbs_g)} g carbs,{" "}
        {nf.format(day.totals.fat_g)} g fat (estimates from the food database).
      </p>
    </div>
  );
}
