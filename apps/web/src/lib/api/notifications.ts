"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, type Schemas, unwrap } from "./client";

export type Notification = Schemas["NotificationOut"];
export type Preference = Schemas["PreferenceOut"];

const keys = {
  all: ["notifications"] as const,
  unread: ["notifications", "unread"] as const,
  list: ["notifications", "list"] as const,
  preferences: ["notifications", "preferences"] as const,
};

/** Polled once a minute, and again when the tab regains focus. */
export function useUnreadCount() {
  return useQuery({
    queryKey: keys.unread,
    queryFn: () => unwrap(api.GET("/api/v1/notifications/unread-count")),
    refetchInterval: 60_000,
    refetchOnWindowFocus: true,
  });
}

export function useNotifications(enabled: boolean) {
  return useQuery({
    queryKey: keys.list,
    queryFn: () => unwrap(api.GET("/api/v1/notifications", { params: { query: { limit: 20 } } })),
    enabled,
  });
}

export function useNotificationActions() {
  const queryClient = useQueryClient();
  const refresh = () => queryClient.invalidateQueries({ queryKey: keys.all });
  return {
    markRead: useMutation({
      mutationFn: (id: string) =>
        unwrap(
          api.POST("/api/v1/notifications/{notification_id}/read", {
            params: { path: { notification_id: id } },
          }),
        ),
      onSuccess: refresh,
    }),
    markAllRead: useMutation({
      mutationFn: () => unwrap(api.POST("/api/v1/notifications/read-all")),
      onSuccess: refresh,
    }),
  };
}

export function usePreferences() {
  return useQuery({
    queryKey: keys.preferences,
    queryFn: () => unwrap(api.GET("/api/v1/notifications/preferences")),
  });
}

export function useSavePreferences() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (preferences: Schemas["PreferenceIn"][]) =>
      unwrap(api.PUT("/api/v1/notifications/preferences", { body: { preferences } })),
    onSuccess: (data) => queryClient.setQueryData(keys.preferences, data),
  });
}
