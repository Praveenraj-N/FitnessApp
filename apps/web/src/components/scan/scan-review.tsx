"use client";

import { AlertTriangle, Droplet, Minus, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { FoodPickerSheet } from "@/components/scan/food-picker-sheet";
import { Button } from "@/components/ui/button";
import { errorMessage, type Schemas } from "@/lib/api/client";
import { type Scan, type ScanItem, useScanEdits } from "@/lib/api/ai";
import { cn } from "@/lib/utils";

const nf = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 });
const MIN_GRAMS = 1;
const MAX_GRAMS = 2000;

type Picking = { mode: "resolve"; item: ScanItem } | { mode: "add"; query: string } | null;

export function ScanReview({ scan }: { scan: Scan }) {
  const edits = useScanEdits(scan.id);
  const [picking, setPicking] = useState<Picking>(null);
  const busy = edits.update.isPending || edits.add.isPending || edits.remove.isPending;

  async function pick(food: Schemas["FoodOut"]) {
    const target = picking;
    setPicking(null);
    try {
      if (target?.mode === "resolve") {
        await edits.update.mutateAsync({ itemId: target.item.id, body: { food_id: food.id } });
      } else {
        const serving = food.servings.find((s) => s.is_default) ?? food.servings[0];
        await edits.add.mutateAsync({ food_id: food.id, grams: serving ? Math.round(serving.grams) : 100 });
      }
    } catch (e) {
      toast.error(errorMessage(e));
    }
  }

  return (
    <section aria-labelledby="detected-heading" className="grid gap-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="detected-heading" className="text-2xl">
          What we found
        </h2>
        <p className="text-sm text-muted-foreground">
          {scan.items.length} {scan.items.length === 1 ? "food" : "foods"}
        </p>
      </div>

      {scan.items.length === 0 ? (
        <p className="rounded-xl border border-dashed p-4 text-sm text-muted-foreground">
          No foods left. Add what you ate, or discard this scan.
        </p>
      ) : (
        <ul className="grid gap-3" aria-busy={busy}>
          {scan.items.map((item) => (
            <ItemCard
              key={item.id}
              item={item}
              scanId={scan.id}
              onChooseFood={() => setPicking({ mode: "resolve", item })}
            />
          ))}
        </ul>
      )}

      <div className="flex flex-wrap gap-2">
        <Button variant="outline" onClick={() => setPicking({ mode: "add", query: "" })}>
          <Plus aria-hidden /> Add a food
        </Button>
        <Button variant="outline" onClick={() => setPicking({ mode: "add", query: "ghee" })}>
          <Droplet aria-hidden /> Add oil or ghee
        </Button>
      </div>
      <p className="flex gap-2 text-sm text-muted-foreground">
        <Droplet className="mt-0.5 size-4 shrink-0 text-turmeric" aria-hidden />
        {scan.hidden_fat_note}
      </p>

      <FoodPickerSheet
        open={picking !== null}
        onOpenChange={(open) => !open && setPicking(null)}
        title={picking?.mode === "resolve" ? "Choose the food" : "Add a food"}
        description={
          picking?.mode === "resolve" && picking.item.detected_label
            ? `The photo looked like “${picking.item.detected_label}”. Pick the closest match.`
            : "Nutrition comes from the FitTrack food database."
        }
        initialQuery={
          picking?.mode === "resolve"
            ? (picking.item.detected_label ?? "")
            : picking?.mode === "add"
              ? picking.query
              : ""
        }
        onPick={pick}
      />
    </section>
  );
}

function ItemCard({
  item,
  scanId,
  onChooseFood,
}: {
  item: ScanItem;
  scanId: string;
  onChooseFood: () => void;
}) {
  const edits = useScanEdits(scanId);
  const [grams, setGrams] = useState(String(item.grams ?? ""));
  const [synced, setSynced] = useState(item.grams);
  // Server updates (e.g. after a stepper tap) replace the local text.
  if (item.grams !== synced) {
    setSynced(item.grams);
    setGrams(String(item.grams ?? ""));
  }
  const inputId = `grams-${item.id}`;
  const label = item.food?.name ?? item.detected_label ?? "Food";

  async function commit(value: number) {
    const next = Math.min(MAX_GRAMS, Math.max(MIN_GRAMS, Math.round(value)));
    setGrams(String(next));
    if (next === item.grams) return;
    try {
      await edits.update.mutateAsync({ itemId: item.id, body: { grams: next } });
    } catch (e) {
      toast.error(errorMessage(e));
      setGrams(String(item.grams ?? ""));
    }
  }

  async function remove() {
    try {
      await edits.remove.mutateAsync(item.id);
    } catch (e) {
      toast.error(errorMessage(e));
    }
  }

  async function choose(food: Schemas["FoodBrief"]) {
    try {
      await edits.update.mutateAsync({ itemId: item.id, body: { food_id: food.id } });
    } catch (e) {
      toast.error(errorMessage(e));
    }
  }

  const step = (item.grams ?? 100) >= 200 ? 25 : 10;

  return (
    <li
      className={cn(
        "grid gap-3 rounded-xl border bg-card p-4",
        !item.food && "border-turmeric/70 bg-turmeric-soft/40",
      )}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="grid min-w-0 gap-0.5">
          {item.food ? (
            <h3 className="text-xl leading-tight">{item.food.name}</h3>
          ) : (
            <h3 className="flex items-center gap-1.5 text-xl leading-tight">
              <AlertTriangle className="size-5 shrink-0 text-turmeric" aria-hidden />
              Unmatched: choose a food
            </h3>
          )}
          {item.detected_label && !item.user_added && (
            <p className="text-sm text-muted-foreground">
              Seen as “{item.detected_label}”
              {item.confidence !== null && `, ${Math.round(item.confidence * 100)}% sure`}
              {item.low_confidence && (
                <span className="ml-2 rounded-full bg-turmeric-soft px-2 py-0.5 text-xs font-semibold text-ink">
                  Low confidence
                </span>
              )}
            </p>
          )}
          {item.user_added && <p className="text-sm text-muted-foreground">Added by you</p>}
        </div>
        <Button variant="ghost" size="icon" aria-label={`Remove ${label}`} onClick={remove}>
          <Trash2 aria-hidden />
        </Button>
      </div>

      {!item.food ? (
        <div className="grid gap-2">
          {item.suggestions.length > 0 && (
            <div>
              <p className="mb-1.5 text-sm font-semibold">Closest foods</p>
              <ul className="flex flex-wrap gap-2">
                {item.suggestions.map((s) => (
                  <li key={s.id}>
                    <Button variant="outline" size="sm" onClick={() => choose(s)}>
                      {s.name}
                    </Button>
                  </li>
                ))}
              </ul>
            </div>
          )}
          <Button variant="outline" className="justify-self-start" onClick={onChooseFood}>
            Search foods
          </Button>
          <p className="text-sm text-muted-foreground">
            We don&apos;t guess nutrition for foods that aren&apos;t in the database. Pick one, or remove it.
          </p>
        </div>
      ) : (
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div className="grid gap-1">
            <label htmlFor={inputId} className="text-sm font-semibold">
              Amount (g)
            </label>
            <div className="flex items-center gap-1">
              <Button
                variant="outline"
                size="icon"
                aria-label={`Less ${label}`}
                onClick={() => commit((item.grams ?? 0) - step)}
              >
                <Minus aria-hidden />
              </Button>
              <input
                id={inputId}
                inputMode="numeric"
                value={grams}
                onChange={(e) => setGrams(e.target.value.replace(/[^\d]/g, ""))}
                onBlur={() => grams && commit(Number(grams))}
                onKeyDown={(e) => e.key === "Enter" && grams && commit(Number(grams))}
                className="h-11 w-20 rounded-lg border border-input bg-surface text-center numeric text-lg outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
              />
              <Button
                variant="outline"
                size="icon"
                aria-label={`More ${label}`}
                onClick={() => commit((item.grams ?? 0) + step)}
              >
                <Plus aria-hidden />
              </Button>
            </div>
            {item.household_measure && !item.user_edited && (
              <p className="text-sm text-muted-foreground">About {item.household_measure}</p>
            )}
          </div>
          <p className="text-right text-sm text-muted-foreground">
            <span className="block numeric text-2xl text-foreground">
              {nf.format(item.calories ?? 0)} kcal
            </span>
            {nf.format(item.protein_g ?? 0)} g protein, {nf.format(item.carbs_g ?? 0)} g carbs,{" "}
            {nf.format(item.fat_g ?? 0)} g fat
          </p>
        </div>
      )}
      {item.notes && <p className="text-sm text-muted-foreground">Note: {item.notes}</p>}
    </li>
  );
}
