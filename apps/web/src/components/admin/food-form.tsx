"use client";

import { Plus, Trash2 } from "lucide-react";
import { useState } from "react";

import { Field, FormAlert, NativeSelect, SubmitButton } from "@/components/forms/field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { Schemas } from "@/lib/api/client";

export interface FoodFormValues {
  name: string;
  aliases: string;
  cuisine: string;
  diet_type: Schemas["DietType"];
  calories_per_100: string;
  protein_per_100: string;
  carbs_per_100: string;
  fat_per_100: string;
  fiber_per_100: string;
  sugar_per_100: string;
  sodium_mg_per_100: string;
  servings: { label: string; grams: string }[];
}

const NUTRIENTS: { key: keyof FoodFormValues; label: string; required?: boolean }[] = [
  { key: "calories_per_100", label: "Calories (kcal)", required: true },
  { key: "protein_per_100", label: "Protein (g)", required: true },
  { key: "carbs_per_100", label: "Carbs (g)", required: true },
  { key: "fat_per_100", label: "Fat (g)", required: true },
  { key: "fiber_per_100", label: "Fibre (g)" },
  { key: "sugar_per_100", label: "Sugar (g)" },
  { key: "sodium_mg_per_100", label: "Sodium (mg)" },
];

export function toForm(food?: Schemas["AdminFoodDetail"]): FoodFormValues {
  const s = (v: number | null | undefined) => (v === null || v === undefined ? "" : String(v));
  return {
    name: food?.name ?? "",
    aliases: food?.aliases.join(", ") ?? "",
    cuisine: food?.cuisine ?? "",
    diet_type: food?.diet_type ?? "veg",
    calories_per_100: s(food?.calories_per_100),
    protein_per_100: s(food?.protein_per_100),
    carbs_per_100: s(food?.carbs_per_100),
    fat_per_100: s(food?.fat_per_100),
    fiber_per_100: s(food?.fiber_per_100),
    sugar_per_100: s(food?.sugar_per_100),
    sodium_mg_per_100: s(food?.sodium_mg_per_100),
    servings: food?.serving_list.map((x) => ({ label: x.label, grams: String(x.grams) })) ?? [],
  };
}

export function numberOrNull(value: string): number | null {
  return value.trim() === "" ? null : Number(value);
}

interface FoodFormProps {
  initial: FoodFormValues;
  nutrientsEditable: boolean;
  submitLabel: string;
  pending: boolean;
  error: string | null;
  onSubmit: (values: FoodFormValues) => void;
}

/** Values are per 100 g. The API checks that calories match the macros. */
export function FoodForm({
  initial,
  nutrientsEditable,
  submitLabel,
  pending,
  error,
  onSubmit,
}: FoodFormProps) {
  const [v, setV] = useState(initial);
  const set = (key: keyof FoodFormValues) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setV((old) => ({ ...old, [key]: e.target.value }));

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        onSubmit(v);
      }}
      noValidate
      className="grid gap-4"
    >
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Name" htmlFor="food-name">
          <Input id="food-name" value={v.name} onChange={set("name")} required maxLength={150} />
        </Field>
        <Field label="Diet" htmlFor="food-diet">
          <NativeSelect id="food-diet" value={v.diet_type} onChange={set("diet_type")}>
            <option value="veg">Vegetarian</option>
            <option value="vegan">Vegan</option>
            <option value="egg">Contains egg</option>
            <option value="non_veg">Non-vegetarian</option>
          </NativeSelect>
        </Field>
        <Field label="Other names" htmlFor="food-aliases" hint="Regional names, comma separated">
          <Input id="food-aliases" value={v.aliases} onChange={set("aliases")} />
        </Field>
        <Field label="Cuisine" htmlFor="food-cuisine">
          <Input id="food-cuisine" value={v.cuisine} onChange={set("cuisine")} maxLength={50} />
        </Field>
      </div>

      <fieldset className="grid gap-2">
        <legend className="mb-1 text-sm font-semibold">Nutrition per 100 g</legend>
        {!nutrientsEditable && (
          <p className="text-sm text-muted-foreground">
            This food comes from an external dataset, so its nutrients are locked to keep their source intact.
          </p>
        )}
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {NUTRIENTS.map((n) => (
            <Field key={n.key} label={n.label} htmlFor={`food-${n.key}`}>
              <Input
                id={`food-${n.key}`}
                inputMode="decimal"
                value={v[n.key] as string}
                onChange={set(n.key)}
                disabled={!nutrientsEditable}
                required={n.required}
              />
            </Field>
          ))}
        </div>
      </fieldset>

      <fieldset className="grid gap-2">
        <legend className="mb-1 text-sm font-semibold">Household portions</legend>
        {v.servings.map((serving, index) => (
          <div key={index} className="flex items-end gap-2">
            <Field label="Portion" htmlFor={`serving-label-${index}`} className="flex-1">
              <Input
                id={`serving-label-${index}`}
                value={serving.label}
                placeholder="1 katori (150 ml)"
                onChange={(e) =>
                  setV((old) => ({
                    ...old,
                    servings: old.servings.map((s, i) => (i === index ? { ...s, label: e.target.value } : s)),
                  }))
                }
              />
            </Field>
            <Field label="Grams" htmlFor={`serving-grams-${index}`} className="w-28">
              <Input
                id={`serving-grams-${index}`}
                inputMode="decimal"
                value={serving.grams}
                onChange={(e) =>
                  setV((old) => ({
                    ...old,
                    servings: old.servings.map((s, i) => (i === index ? { ...s, grams: e.target.value } : s)),
                  }))
                }
              />
            </Field>
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label={`Remove portion ${index + 1}`}
              onClick={() =>
                setV((old) => ({ ...old, servings: old.servings.filter((_, i) => i !== index) }))
              }
            >
              <Trash2 aria-hidden />
            </Button>
          </div>
        ))}
        <Button
          type="button"
          variant="outline"
          size="sm"
          className="justify-self-start"
          onClick={() => setV((old) => ({ ...old, servings: [...old.servings, { label: "", grams: "" }] }))}
        >
          <Plus aria-hidden /> Add portion
        </Button>
      </fieldset>

      <FormAlert message={error} />
      <SubmitButton pending={pending} pendingLabel="Saving…" className="justify-self-start">
        {submitLabel}
      </SubmitButton>
    </form>
  );
}
