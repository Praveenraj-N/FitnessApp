"use client";

import { useMe } from "@/lib/api/queries";
import { todayIn } from "@/lib/dates";
import type { UnitSystem } from "@/lib/units";

/** The user's unit system and today (in their profile timezone) for the progress screens. */
export function useProgressContext(): { units: UnitSystem; today: string | null; currentKg: number | null } {
  const me = useMe();
  const profile = me.data?.profile;
  return {
    units: (profile?.unit_system ?? "metric") as UnitSystem,
    today: me.data ? todayIn(profile?.timezone ?? "Asia/Kolkata") : null,
    currentKg: profile ? Number(profile.weight_kg) : null,
  };
}
