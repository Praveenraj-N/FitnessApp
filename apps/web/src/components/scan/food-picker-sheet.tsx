"use client";

import { Loader2, Search } from "lucide-react";
import { useState } from "react";

import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import type { Schemas } from "@/lib/api/client";
import { useDebouncedValue, useFoodSearch } from "@/lib/api/nutrition";

interface FoodPickerSheetProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: string;
  initialQuery?: string;
  onPick: (food: Schemas["FoodOut"]) => void;
}

/** Picks a food from the database; nutrition always comes from there, never from the scan. */
export function FoodPickerSheet({
  open,
  onOpenChange,
  title,
  description,
  initialQuery = "",
  onPick,
}: FoodPickerSheetProps) {
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="bottom" className="mx-auto max-h-[85dvh] w-full max-w-lg rounded-t-2xl pb-4">
        <SheetHeader>
          <SheetTitle className="font-heading text-2xl">{title}</SheetTitle>
          {description && <SheetDescription>{description}</SheetDescription>}
        </SheetHeader>
        {open && <Picker initialQuery={initialQuery} onPick={onPick} />}
      </SheetContent>
    </Sheet>
  );
}

function Picker({
  initialQuery,
  onPick,
}: {
  initialQuery: string;
  onPick: (food: Schemas["FoodOut"]) => void;
}) {
  const [query, setQuery] = useState(initialQuery);
  const debounced = useDebouncedValue(query);
  const search = useFoodSearch(debounced, null);
  const results = search.data?.items ?? [];

  return (
    <div className="grid min-h-0 gap-3 overflow-hidden px-4">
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
          placeholder="Search foods, e.g. dosa, dal, curd"
          aria-label="Search foods"
          className="h-12 w-full rounded-lg border border-input bg-surface pr-3 pl-10 text-base outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
        />
      </div>
      <div className="min-h-0 overflow-y-auto" aria-live="polite">
        {!query.trim() ? (
          <p className="py-4 text-sm text-muted-foreground">Type a food name to search.</p>
        ) : search.isFetching && results.length === 0 ? (
          <p className="flex items-center gap-2 py-4 text-sm text-muted-foreground">
            <Loader2 className="size-4 animate-spin" aria-hidden /> Searching…
          </p>
        ) : results.length === 0 ? (
          <p className="py-4 text-sm text-muted-foreground">
            No foods match &ldquo;{query.trim()}&rdquo;. Try another name, or remove this item and add it to
            your diary as a custom food.
          </p>
        ) : (
          <ul className="grid gap-1" aria-label="Foods">
            {results.map((food) => (
              <li key={food.id}>
                <button
                  type="button"
                  onClick={() => onPick(food)}
                  className="flex min-h-12 w-full items-center justify-between gap-3 rounded-lg px-3 py-2 text-left hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none"
                >
                  <span className="min-w-0">
                    <span className="block font-semibold">{food.name}</span>
                    {food.aliases.length > 0 && (
                      <span className="block truncate text-sm text-muted-foreground">
                        {food.aliases.slice(0, 3).join(", ")}
                      </span>
                    )}
                  </span>
                  <span className="shrink-0 text-sm text-muted-foreground">
                    <span className="numeric text-base text-foreground">
                      {Math.round(food.calories_per_100)}
                    </span>{" "}
                    kcal / 100 g
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
