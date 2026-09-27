"use client";

import { useSearchParams } from "next/navigation";

import { useMe } from "@/lib/api/queries";
import { hourIn, isIsoDate, todayIn } from "@/lib/dates";
import { isMealType, mealForHour, type MealType } from "@/lib/meals";

/**
 * The user's today (in their profile timezone), the diary date from `?date=`, and the meal from
 * `?meal=` or the time of day.
 */
export function useDiaryContext(): {
  today: string | null;
  date: string | null;
  meal: MealType;
  timezone: string;
} {
  const me = useMe();
  const params = useSearchParams();
  const timezone = me.data?.profile?.timezone ?? "Asia/Kolkata";
  const today = me.data ? todayIn(timezone) : null;
  const dateParam = params.get("date");
  const mealParam = params.get("meal");
  return {
    today,
    date: isIsoDate(dateParam) ? dateParam : today,
    meal: isMealType(mealParam) ? mealParam : mealForHour(hourIn(timezone)),
    timezone,
  };
}
