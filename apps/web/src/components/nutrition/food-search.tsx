"use client";

import { Loader2, Plus, Search, Star, X } from "lucide-react";
import { useState } from "react";

import { EmptyState } from "@/components/states";
import type { Schemas } from "@/lib/api/client";
import {
  useDebouncedValue,
  useFavoriteFoods,
  useFoodSearch,
  useLogFood,
  useRecentFoods,
} from "@/lib/api/nutrition";
import { formatQuantity, portionNutrients, type MealType } from "@/lib/meals";
import { cn } from "@/lib/utils";

interface FoodSearchProps {
  date: string;
  meal: MealType;
  diet: Schemas["DietPreference"] | null;
  onPick: (food: Schemas["FoodOut"], portion?: { servingId: string | null; quantity: number }) => void;
  onCreateCustom: (name: string) => void;
}

function defaultPortion(food: Schemas["FoodOut"]) {
  const serving = food.servings.find((s) => s.is_default) ?? food.servings[0];
  return serving
    ? { servingId: serving.id, quantity: 1, label: serving.label }
    : { servingId: null, quantity: 100, label: "100 g" };
}

/**
 * Search box with results; with an empty query it shows recent foods (one-tap relog with the
 * last portion) and favourites.
 */
export function FoodSearch({ date, meal, diet, onPick, onCreateCustom }: FoodSearchProps) {
  const [query, setQuery] = useState("");
  const [vegOnly, setVegOnly] = useState(diet === "vegetarian" || diet === "vegan" || diet === "eggetarian");
  const debounced = useDebouncedValue(query);
  const search = useFoodSearch(
    debounced,
    vegOnly ? (diet === "vegan" ? "vegan" : diet === "eggetarian" ? "eggetarian" : "vegetarian") : null,
  );
  const recent = useRecentFoods();
  const favorites = useFavoriteFoods();
  const logFood = useLogFood();
  const searching = query.trim().length > 0;

  return (
    <div className="grid gap-4">
      <div className="relative">
        <Search
          className="pointer-events-none absolute top-1/2 left-3 size-5 -translate-y-1/2 text-muted-foreground"
          aria-hidden
        />
        <input
          type="search"
          autoFocus
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search foods, e.g. idli, dal, chicken"
          aria-label="Search foods"
          className="h-12 w-full rounded-xl border border-input bg-surface pr-11 pl-10 text-base outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 [&::-webkit-search-cancel-button]:hidden"
        />
        {query && (
          <button
            type="button"
            onClick={() => setQuery("")}
            className="absolute top-1/2 right-2 flex size-8 -translate-y-1/2 items-center justify-center rounded-full text-muted-foreground hover:bg-muted"
            aria-label="Clear search"
          >
            <X className="size-4" />
          </button>
        )}
      </div>

      {diet && diet !== "non_vegetarian" && diet !== "custom" && (
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={vegOnly}
            onChange={(e) => setVegOnly(e.target.checked)}
            className="size-4 accent-[var(--leaf)]"
          />
          Only show foods that fit my {diet === "eggetarian" ? "eggetarian" : diet} diet
        </label>
      )}

      {searching ? (
        <section aria-label="Search results" aria-busy={search.isFetching}>
          {search.isPending ? (
            <p className="flex items-center gap-2 py-4 text-muted-foreground">
              <Loader2 className="size-4 animate-spin" aria-hidden /> Searching…
            </p>
          ) : search.data && search.data.items.length > 0 ? (
            <ul className="divide-y rounded-xl border bg-card">
              {search.data.items.map((food) => (
                <FoodRow key={food.id} food={food} onPick={() => onPick(food)} />
              ))}
            </ul>
          ) : (
            <EmptyState
              title={`No foods match “${query.trim()}”`}
              description="Try another spelling or a simpler name. If it's a family recipe or packaged food, add it with the values you know."
            />
          )}
          <button
            type="button"
            onClick={() => onCreateCustom(query.trim())}
            className="mt-3 flex items-center gap-2 text-sm font-semibold text-primary underline-offset-4 hover:underline"
          >
            <Plus className="size-4" aria-hidden /> Add “{query.trim()}” as a custom food
          </button>
        </section>
      ) : (
        <>
          <section aria-labelledby="recent-heading">
            <h2 id="recent-heading" className="mb-2 text-xl">
              Recent
            </h2>
            {recent.data && recent.data.length > 0 ? (
              <ul className="divide-y rounded-xl border bg-card">
                {recent.data.slice(0, 10).map((r) => {
                  const portion = { servingId: r.serving_id, quantity: r.quantity };
                  const serving = r.food.servings.find((s) => s.id === r.serving_id);
                  const label = serving
                    ? `${r.quantity === 1 ? "" : `${formatQuantity(r.quantity)} × `}${serving.label}`
                    : `${formatQuantity(r.quantity)} g`;
                  const kcal = Math.round(portionNutrients(r.food, r.serving_id, r.quantity).calories);
                  return (
                    <FoodRow
                      key={r.food.id}
                      food={r.food}
                      detail={`${label}, ${kcal} kcal`}
                      onPick={() => onPick(r.food, portion)}
                      quickLog={{
                        label: `Log ${label} ${r.food.name} again`,
                        pending: logFood.isPending && logFood.variables?.food.id === r.food.id,
                        onClick: () =>
                          logFood.mutate({
                            food: r.food,
                            servingId: r.serving_id,
                            quantity: r.quantity,
                            mealType: meal,
                            date,
                          }),
                      }}
                    />
                  );
                })}
              </ul>
            ) : (
              <p className="text-sm text-muted-foreground">
                Foods you log appear here, ready to log again in one tap.
              </p>
            )}
          </section>

          {favorites.data && favorites.data.length > 0 && (
            <section aria-labelledby="favorites-heading">
              <h2 id="favorites-heading" className="mb-2 flex items-center gap-2 text-xl">
                <Star className="size-4 fill-turmeric text-turmeric" aria-hidden /> Favourites
              </h2>
              <ul className="divide-y rounded-xl border bg-card">
                {favorites.data.map((food) => (
                  <FoodRow key={food.id} food={food} onPick={() => onPick(food)} />
                ))}
              </ul>
            </section>
          )}
        </>
      )}
    </div>
  );
}

function FoodRow({
  food,
  detail,
  onPick,
  quickLog,
}: {
  food: Schemas["FoodOut"];
  detail?: string;
  onPick: () => void;
  quickLog?: { label: string; pending: boolean; onClick: () => void };
}) {
  const portion = defaultPortion(food);
  const kcal = Math.round(portionNutrients(food, portion.servingId, portion.quantity).calories);
  return (
    <li className="flex items-center">
      <button
        type="button"
        onClick={onPick}
        className="flex min-h-14 flex-1 flex-col items-start px-4 py-2.5 text-left hover:bg-muted/60"
      >
        <span className="font-semibold">
          {food.name}
          {food.is_custom && <span className="ml-2 text-xs font-normal text-muted-foreground">Custom</span>}
        </span>
        <span className="text-sm text-muted-foreground">{detail ?? `${portion.label}, ${kcal} kcal`}</span>
      </button>
      {quickLog && (
        <button
          type="button"
          onClick={quickLog.onClick}
          disabled={quickLog.pending}
          aria-label={quickLog.label}
          className={cn(
            "mr-2 flex size-10 shrink-0 items-center justify-center rounded-full border text-primary hover:bg-accent",
            quickLog.pending && "opacity-60",
          )}
        >
          {quickLog.pending ? <Loader2 className="size-4 animate-spin" /> : <Plus className="size-5" />}
        </button>
      )}
    </li>
  );
}
