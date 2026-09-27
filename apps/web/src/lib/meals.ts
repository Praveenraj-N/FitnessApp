import type { Schemas } from "@/lib/api/client";

export type MealType = Schemas["MealType"];

export const MEALS: { value: MealType; label: string }[] = [
  { value: "breakfast", label: "Breakfast" },
  { value: "lunch", label: "Lunch" },
  { value: "dinner", label: "Dinner" },
  { value: "snack", label: "Snacks" },
];

export function mealLabel(meal: MealType): string {
  return MEALS.find((m) => m.value === meal)?.label ?? meal;
}

export function isMealType(value: string | null | undefined): value is MealType {
  return MEALS.some((m) => m.value === value);
}

/** A sensible default for "what am I logging right now" in Indian meal timings. */
export function mealForHour(hour: number): MealType {
  if (hour >= 5 && hour < 11) return "breakfast";
  if (hour >= 11 && hour < 16) return "lunch";
  if (hour >= 19 || hour < 2) return "dinner";
  return "snack";
}

/** Grams eaten and nutrients for a portion, mirroring the API's calculation. */
export function portionNutrients(
  food: Schemas["FoodOut"],
  servingId: string | null,
  quantity: number,
): { grams: number; calories: number; protein: number; carbs: number; fat: number } {
  const serving = servingId ? food.servings.find((s) => s.id === servingId) : undefined;
  const grams = serving ? serving.grams * quantity : quantity;
  const scale = (per100: number) => Math.round((per100 * grams) / 10) / 10; // 0.1 precision, like the API
  return {
    grams: Math.round(grams * 10) / 10,
    calories: scale(food.calories_per_100),
    protein: scale(food.protein_per_100),
    carbs: scale(food.carbs_per_100),
    fat: scale(food.fat_per_100),
  };
}

export function formatQuantity(quantity: number): string {
  return Number.isInteger(quantity) ? String(quantity) : String(Math.round(quantity * 100) / 100);
}

/** "2 × 1 piece" or "150 g". */
export function portionText(entry: {
  serving_label: string | null;
  quantity: number;
  amount_g: number | null;
}) {
  if (entry.serving_label) {
    return entry.quantity === 1
      ? entry.serving_label
      : `${formatQuantity(entry.quantity)} × ${entry.serving_label}`;
  }
  return entry.amount_g ? `${formatQuantity(entry.amount_g)} g` : "";
}
