"use client";

import { useQuery } from "@tanstack/react-query";
import { Minus, Plus, Star } from "lucide-react";
import { useId, useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { api, errorMessage, type Schemas, unwrap } from "@/lib/api/client";
import { useInvalidateNutrition, useLogFood, useToggleFavorite } from "@/lib/api/nutrition";
import { formatQuantity, MEALS, mealLabel, portionNutrients, type MealType } from "@/lib/meals";
import { cn } from "@/lib/utils";

const GRAMS = "grams";

type Target =
  | {
      kind: "new";
      food: Schemas["FoodOut"];
      servingId?: string | null;
      quantity?: number;
      meal: MealType;
      date: string;
    }
  | { kind: "edit"; entry: Schemas["FoodLogOut"] };

interface LogFoodSheetProps {
  target: Target | null;
  onOpenChange: (open: boolean) => void;
}

/** Log a new portion, or change/remove an existing diary entry. */
export function LogFoodSheet({ target, onOpenChange }: LogFoodSheetProps) {
  const entryFoodId = target?.kind === "edit" ? target.entry.food_id : null;
  const food = useQuery({
    queryKey: ["nutrition", "food", entryFoodId],
    queryFn: () =>
      unwrap(api.GET("/api/v1/nutrition/foods/{food_id}", { params: { path: { food_id: entryFoodId! } } })),
    enabled: !!entryFoodId,
  });
  const resolvedFood = target?.kind === "new" ? target.food : food.data;

  return (
    <Sheet open={target !== null} onOpenChange={onOpenChange}>
      <SheetContent
        side="bottom"
        className="mx-auto max-h-[92dvh] w-full max-w-lg overflow-y-auto rounded-t-2xl pb-[max(1rem,env(safe-area-inset-bottom))]"
      >
        {target && (
          <PortionEditor
            // Reset the form whenever a different food/entry opens.
            key={target.kind === "new" ? `new-${target.food.id}` : `edit-${target.entry.id}`}
            target={target}
            food={resolvedFood ?? null}
            loadingFood={!!entryFoodId && food.isPending}
            onDone={() => onOpenChange(false)}
          />
        )}
      </SheetContent>
    </Sheet>
  );
}

function PortionEditor({
  target,
  food,
  loadingFood,
  onDone,
}: {
  target: Target;
  food: Schemas["FoodOut"] | null;
  loadingFood: boolean;
  onDone: () => void;
}) {
  const entry = target.kind === "edit" ? target.entry : null;
  const defaultServing = food?.servings.find((s) => s.is_default)?.id ?? food?.servings[0]?.id ?? null;
  const initialServing =
    target.kind === "new"
      ? target.servingId !== undefined
        ? target.servingId
        : defaultServing
      : entry!.serving_id;
  const [servingId, setServingId] = useState<string>(initialServing ?? GRAMS);
  const [quantityText, setQuantityText] = useState(
    formatQuantity(target.kind === "new" ? (target.quantity ?? (initialServing ? 1 : 100)) : entry!.quantity),
  );
  const [meal, setMeal] = useState<MealType>(target.kind === "new" ? target.meal : entry!.meal_type);
  const [busy, setBusy] = useState(false);
  const [favorite, setFavorite] = useState<boolean | null>(null);
  const quantityId = useId();
  const logFood = useLogFood();
  const invalidate = useInvalidateNutrition();
  const toggleFavorite = useToggleFavorite();

  const byGrams = servingId === GRAMS;
  const quantity = Number(quantityText);
  const quantityValid = Number.isFinite(quantity) && quantity > 0 && quantity <= (byGrams ? 5000 : 50);
  const preview = food && quantityValid ? portionNutrients(food, byGrams ? null : servingId, quantity) : null;
  const title = food?.name ?? entry?.food_name ?? "";

  function step(direction: 1 | -1) {
    const size = byGrams ? 10 : 0.5;
    const next = Math.max(size, (Number.isFinite(quantity) ? quantity : 0) + direction * size);
    setQuantityText(formatQuantity(Math.round(next * 100) / 100));
  }

  function chooseServing(next: string) {
    // Keep the amount roughly the same when switching between servings and grams.
    if (food && quantityValid) {
      const grams = portionNutrients(food, byGrams ? null : servingId, quantity).grams;
      if (next === GRAMS) setQuantityText(formatQuantity(Math.round(grams)));
      else if (byGrams) setQuantityText("1");
    }
    setServingId(next);
  }

  async function save() {
    if (!quantityValid) return;
    if (target.kind === "new") {
      logFood.mutate(
        {
          food: target.food,
          servingId: byGrams ? null : servingId,
          quantity,
          mealType: meal,
          date: target.date,
        },
        { onSuccess: onDone },
      );
      return;
    }
    setBusy(true);
    try {
      const body: Schemas["FoodLogUpdate"] = { meal_type: meal };
      if (entry!.food_id) {
        body.serving_id = byGrams ? null : servingId;
        body.quantity = quantity;
      }
      await unwrap(
        api.PATCH("/api/v1/nutrition/logs/{log_id}", { params: { path: { log_id: entry!.id } }, body }),
      );
      invalidate();
      toast.success("Entry updated");
      onDone();
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    setBusy(true);
    try {
      await unwrap(
        api.DELETE("/api/v1/nutrition/logs/{log_id}", { params: { path: { log_id: entry!.id } } }),
      );
      invalidate();
      toast.success(`Removed ${entry!.food_name}`);
      onDone();
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setBusy(false);
    }
  }

  const pending = busy || logFood.isPending;
  const quickAdd = entry !== null && entry.food_id === null;

  return (
    <div className="grid gap-5 px-4 pb-2">
      <SheetHeader className="flex-row items-start justify-between gap-3 px-0 pr-10">
        <div className="grid gap-1">
          <SheetTitle className="font-heading text-2xl">{title}</SheetTitle>
          <SheetDescription>
            {food
              ? `${Math.round(food.calories_per_100)} kcal per 100 g. ${food.is_custom ? "Your custom food." : "Values from USDA FoodData Central."}`
              : quickAdd
                ? "Quick-add entry"
                : loadingFood
                  ? "Loading…"
                  : ""}
          </SheetDescription>
        </div>
        {food && (
          <FavoriteButton
            name={food.name}
            active={favorite ?? food.is_favorite}
            onToggle={(next) => {
              setFavorite(next);
              toggleFavorite.mutate(
                { foodId: food.id, favorite: next },
                { onError: () => setFavorite(!next) },
              );
            }}
          />
        )}
      </SheetHeader>

      {food && (
        <>
          <fieldset>
            <legend className="mb-2 text-sm font-semibold">Portion</legend>
            <div className="flex flex-wrap gap-2">
              {[
                ...food.servings.map((s) => ({
                  id: s.id,
                  // Labels like "1 katori (150 ml)" already state their size.
                  label: /\(\d+(\.\d+)?\s?(g|ml)\)$/.test(s.label)
                    ? s.label
                    : `${s.label} (${formatQuantity(s.grams)} g)`,
                })),
                { id: GRAMS, label: "Grams" },
              ].map((option) => (
                <button
                  key={option.id}
                  type="button"
                  aria-pressed={servingId === option.id}
                  onClick={() => chooseServing(option.id)}
                  className={cn(
                    "min-h-9 rounded-full border px-3 text-sm",
                    servingId === option.id
                      ? "border-primary bg-primary text-primary-foreground"
                      : "hover:border-steel-strong bg-surface",
                  )}
                >
                  {option.label}
                </button>
              ))}
            </div>
          </fieldset>

          <div className="grid gap-2">
            <label htmlFor={quantityId} className="text-sm font-semibold">
              {byGrams ? "Amount (g)" : "How many"}
            </label>
            <div className="flex items-center gap-2">
              <Button type="button" variant="outline" size="icon" onClick={() => step(-1)} aria-label="Less">
                <Minus />
              </Button>
              <input
                id={quantityId}
                inputMode="decimal"
                value={quantityText}
                onChange={(e) => setQuantityText(e.target.value)}
                aria-invalid={!quantityValid}
                className="h-11 w-24 rounded-lg border border-input bg-surface text-center numeric text-2xl outline-none focus-visible:ring-3 focus-visible:ring-ring/50 aria-invalid:border-destructive"
              />
              <Button type="button" variant="outline" size="icon" onClick={() => step(1)} aria-label="More">
                <Plus />
              </Button>
            </div>
            {!quantityValid && (
              <p role="alert" className="text-sm font-medium text-destructive">
                Enter an amount above 0{byGrams ? " (up to 5,000 g)." : " (up to 50)."}
              </p>
            )}
          </div>
        </>
      )}

      <fieldset>
        <legend className="mb-2 text-sm font-semibold">Meal</legend>
        <div className="grid grid-cols-4 gap-1 rounded-lg border bg-surface p-1">
          {MEALS.map((m) => (
            <button
              key={m.value}
              type="button"
              aria-pressed={meal === m.value}
              onClick={() => setMeal(m.value)}
              className={cn(
                "rounded-md py-2 text-sm",
                meal === m.value
                  ? "bg-primary font-semibold text-primary-foreground"
                  : "text-muted-foreground",
              )}
            >
              {m.label}
            </button>
          ))}
        </div>
      </fieldset>

      {(preview || quickAdd) && (
        <div className="flex items-end justify-between gap-4 rounded-xl bg-muted/60 p-4" aria-live="polite">
          <div>
            <p className="text-sm text-muted-foreground">
              Estimated{preview ? ` for ${formatQuantity(preview.grams)} g` : ""}
            </p>
            <p>
              <span className="numeric text-4xl">{Math.round(preview?.calories ?? entry!.calories)}</span>{" "}
              kcal
            </p>
          </div>
          <dl className="grid grid-cols-3 gap-3 text-right text-sm">
            {(
              [
                ["Protein", preview?.protein ?? entry!.protein_g, "bg-protein"],
                ["Carbs", preview?.carbs ?? entry!.carbs_g, "bg-carbs"],
                ["Fat", preview?.fat ?? entry!.fat_g, "bg-fat"],
              ] as const
            ).map(([label, value, color]) => (
              <div key={label}>
                <dt className="flex items-center justify-end gap-1 text-muted-foreground">
                  <span className={cn("size-2 rounded-full", color)} aria-hidden />
                  {label}
                </dt>
                <dd className="numeric text-lg">{Math.round(value * 10) / 10} g</dd>
              </div>
            ))}
          </dl>
        </div>
      )}

      <div className="flex flex-wrap gap-2">
        <Button
          size="lg"
          className="flex-1"
          onClick={save}
          disabled={pending || (!!food && !quantityValid) || loadingFood}
        >
          {target.kind === "new" ? `Log to ${mealLabel(meal).toLowerCase()}` : "Save changes"}
        </Button>
        {entry && (
          <Button size="lg" variant="destructive" onClick={remove} disabled={pending}>
            Remove
          </Button>
        )}
      </div>
    </div>
  );
}

function FavoriteButton({
  name,
  active,
  onToggle,
}: {
  name: string;
  active: boolean;
  onToggle: (next: boolean) => void;
}) {
  return (
    <Button
      variant="ghost"
      size="icon"
      aria-pressed={active}
      aria-label={active ? `Remove ${name} from favourites` : `Add ${name} to favourites`}
      onClick={() => onToggle(!active)}
    >
      <Star className={cn("size-5", active && "fill-turmeric text-turmeric")} />
    </Button>
  );
}
