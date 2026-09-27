"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "./client";

export const queryKeys = {
  me: ["me"] as const,
  metrics: ["me", "metrics"] as const,
  goals: ["me", "goals"] as const,
  sessions: ["me", "sessions"] as const,
};

export function useMe() {
  return useQuery({
    queryKey: queryKeys.me,
    queryFn: () => unwrap(api.GET("/api/v1/users/me")),
  });
}

export function useMetrics(enabled = true) {
  return useQuery({
    queryKey: queryKeys.metrics,
    queryFn: () => unwrap(api.GET("/api/v1/users/me/metrics")),
    enabled,
  });
}

export function useGoals() {
  return useQuery({
    queryKey: queryKeys.goals,
    queryFn: () => unwrap(api.GET("/api/v1/users/me/goals")),
  });
}

export function useSessions() {
  return useQuery({
    queryKey: queryKeys.sessions,
    queryFn: () => unwrap(api.GET("/api/v1/users/me/sessions")),
  });
}

/** Everything derived from the profile or goals is stale after either changes. */
export function useInvalidateMe() {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: queryKeys.me });
}
