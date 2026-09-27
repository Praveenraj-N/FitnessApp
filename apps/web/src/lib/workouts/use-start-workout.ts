"use client";

import { useMutation } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { toast } from "sonner";

import { ApiError, api, errorMessage, unwrap } from "@/lib/api/client";
import { useInvalidateWorkouts } from "@/lib/api/workouts";

/** Starts a workout (from a plan day or empty) and opens the logger; resumes one in progress. */
export function useStartWorkout() {
  const router = useRouter();
  const invalidate = useInvalidateWorkouts();
  return useMutation({
    mutationFn: (input: { planDayId?: string | null; name?: string }) =>
      unwrap(
        api.POST("/api/v1/workouts/sessions", {
          body: {
            client_id: crypto.randomUUID(),
            plan_day_id: input.planDayId ?? null,
            name: input.name ?? null,
          },
        }),
      ),
    onSuccess: (session) => {
      void invalidate();
      router.push(`/workouts/session/${session.id}`);
    },
    onError: (error) => {
      const existing =
        error instanceof ApiError && error.code === "ACTIVE_SESSION_EXISTS" ? error.details[0]?.issue : null;
      if (existing) {
        toast.info("You already have a workout in progress. Opening it.");
        router.push(`/workouts/session/${existing}`);
      } else {
        toast.error(errorMessage(error));
      }
    },
  });
}
