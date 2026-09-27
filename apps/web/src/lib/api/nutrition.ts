"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { mealLabel, type MealType } from "@/lib/meals";

import { api, errorMessage, type Schemas, unwrap } from "./client";

export const nutritionKeys = {
  all: ["nutrition"] as const,
  diary: (date: string) => ["nutrition", "diary", date] as const,
  search: (q: string, diet: string | null) => ["nutrition", "search", q, diet] as const,
  recent: ["nutrition", "recent"] as const,
  favorites: ["nutrition", "favorites"] as const,
  savedMeals: ["nutrition", "saved-meals"] as const,
  analytics: (start: string, end: string) => ["nutrition", "analytics", start, end] as const,
};

export function useDebouncedValue<T>(value: T, delayMs = 250): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const id = setTimeout(() => setDebounced(value), delayMs);
    return () => clearTimeout(id);
  }, [value, delayMs]);
  return debounced;
}

export function useDiary(date: string | null) {
  return useQuery({
    queryKey: nutritionKeys.diary(date ?? ""),
    queryFn: () => unwrap(api.GET("/api/v1/nutrition/diary", { params: { query: { date: date! } } })),
    enabled: !!date,
  });
}

export function useFoodSearch(query: string, diet: Schemas["DietPreference"] | null) {
  const q = query.trim();
  return useQuery({
    queryKey: nutritionKeys.search(q, diet),
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/nutrition/foods", {
          params: { query: { q, limit: 25, ...(diet ? { diet } : {}) } },
          signal,
        }),
      ),
    enabled: q.length > 0,
    placeholderData: keepPreviousData,
    staleTime: 5 * 60_000,
  });
}

export function useRecentFoods() {
  return useQuery({
    queryKey: nutritionKeys.recent,
    queryFn: () => unwrap(api.GET("/api/v1/nutrition/foods/recent")),
  });
}

export function useFavoriteFoods() {
  return useQuery({
    queryKey: nutritionKeys.favorites,
    queryFn: () => unwrap(api.GET("/api/v1/nutrition/foods/favorites")),
  });
}

export function useSavedMeals() {
  return useQuery({
    queryKey: nutritionKeys.savedMeals,
    queryFn: () => unwrap(api.GET("/api/v1/nutrition/saved-meals")),
  });
}

export function useNutritionAnalytics(start: string | null, end: string | null) {
  return useQuery({
    queryKey: nutritionKeys.analytics(start ?? "", end ?? ""),
    queryFn: () =>
      unwrap(api.GET("/api/v1/nutrition/analytics", { params: { query: { start: start!, end: end! } } })),
    enabled: !!start && !!end,
  });
}

/** Everything nutrition-related (diary, recents, dashboard) refreshes after any write. */
export function useInvalidateNutrition() {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: nutritionKeys.all });
}

export interface LogFoodInput {
  food: Schemas["FoodOut"];
  servingId: string | null;
  quantity: number;
  mealType: MealType;
  date: string;
}

/** Logs a portion and offers Undo in the toast. */
export function useLogFood() {
  const invalidate = useInvalidateNutrition();
  return useMutation({
    mutationFn: (input: LogFoodInput) =>
      unwrap(
        api.POST("/api/v1/nutrition/logs", {
          body: {
            food_id: input.food.id,
            serving_id: input.servingId,
            quantity: input.quantity,
            meal_type: input.mealType,
            log_date: input.date,
          },
        }),
      ),
    onSuccess: (entry) => {
      invalidate();
      toast.success(`Logged ${entry.food_name} to ${mealLabel(entry.meal_type).toLowerCase()}`, {
        action: {
          label: "Undo",
          onClick: () => {
            void unwrap(
              api.DELETE("/api/v1/nutrition/logs/{log_id}", { params: { path: { log_id: entry.id } } }),
            ).then(invalidate, (e) => toast.error(errorMessage(e)));
          },
        },
      });
    },
    onError: (error) => toast.error(errorMessage(error)),
  });
}

export function useToggleFavorite() {
  const invalidate = useInvalidateNutrition();
  return useMutation({
    mutationFn: ({ foodId, favorite }: { foodId: string; favorite: boolean }) => {
      const params = { params: { path: { food_id: foodId } } };
      return favorite
        ? unwrap(api.PUT("/api/v1/nutrition/foods/{food_id}/favorite", params))
        : unwrap(api.DELETE("/api/v1/nutrition/foods/{food_id}/favorite", params));
    },
    onSuccess: invalidate,
    onError: (error) => toast.error(errorMessage(error)),
  });
}
