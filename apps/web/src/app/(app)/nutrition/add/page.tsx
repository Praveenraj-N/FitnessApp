"use client";

import { Zap } from "lucide-react";
import Link from "next/link";
import { Suspense, useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { CustomFoodSheet } from "@/components/nutrition/custom-food-sheet";
import { FoodSearch } from "@/components/nutrition/food-search";
import { LogFoodSheet } from "@/components/nutrition/log-food-sheet";
import { QuickAddCaloriesSheet } from "@/components/nutrition/quick-add-sheet";
import { PageSkeleton } from "@/components/states";
import { Button } from "@/components/ui/button";
import type { Schemas } from "@/lib/api/client";
import { useMe } from "@/lib/api/queries";
import { dayLabel } from "@/lib/dates";
import { mealLabel, MEALS, type MealType } from "@/lib/meals";
import { useDiaryContext } from "@/lib/use-diary-context";
import { cn } from "@/lib/utils";

function AddFood() {
  const me = useMe();
  const context = useDiaryContext();
  const [meal, setMeal] = useState<MealType | null>(null);
  const [picked, setPicked] = useState<{
    food: Schemas["FoodOut"];
    servingId?: string | null;
    quantity?: number;
  } | null>(null);
  const [customName, setCustomName] = useState<string | null>(null);
  const [quickAdd, setQuickAdd] = useState(false);

  if (!context.date || !context.today) return <PageSkeleton label="Loading" />;
  const date = context.date;
  const activeMeal = meal ?? context.meal;

  return (
    <>
      <PageHeader
        title="Add food"
        description={
          <>
            Logging to {mealLabel(activeMeal).toLowerCase()}, {dayLabel(date, context.today).toLowerCase()}.{" "}
            <Link
              href={`/nutrition?date=${date}`}
              className="font-semibold text-primary underline underline-offset-4"
            >
              View diary
            </Link>
          </>
        }
      />
      <div className="grid max-w-2xl gap-5">
        <div
          className="grid grid-cols-4 gap-1 rounded-lg border bg-surface p-1"
          role="group"
          aria-label="Meal"
        >
          {MEALS.map((m) => (
            <button
              key={m.value}
              type="button"
              aria-pressed={activeMeal === m.value}
              onClick={() => setMeal(m.value)}
              className={cn(
                "rounded-md py-2 text-sm",
                activeMeal === m.value
                  ? "bg-primary font-semibold text-primary-foreground"
                  : "text-muted-foreground",
              )}
            >
              {m.label}
            </button>
          ))}
        </div>

        <FoodSearch
          date={date}
          meal={activeMeal}
          diet={me.data?.profile?.diet_preference ?? null}
          onPick={(food, portion) => setPicked({ food, ...portion })}
          onCreateCustom={(name) => setCustomName(name)}
        />

        <Button variant="outline" className="justify-self-start" onClick={() => setQuickAdd(true)}>
          <Zap aria-hidden /> Quick add calories
        </Button>
      </div>

      <LogFoodSheet
        target={picked ? { kind: "new", ...picked, meal: activeMeal, date } : null}
        onOpenChange={(open) => !open && setPicked(null)}
      />
      <CustomFoodSheet
        initialName={customName}
        onOpenChange={(open) => !open && setCustomName(null)}
        onCreated={(food) => {
          setCustomName(null);
          setPicked({ food });
        }}
      />
      <QuickAddCaloriesSheet open={quickAdd} onOpenChange={setQuickAdd} date={date} meal={activeMeal} />
    </>
  );
}

export default function AddFoodPage() {
  return (
    <Suspense fallback={<PageSkeleton label="Loading" />}>
      <AddFood />
    </Suspense>
  );
}
