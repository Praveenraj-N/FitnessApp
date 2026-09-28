"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, type Schemas, unwrap } from "./client";

export type Metric = Schemas["TimeSeries"]["metric"];

const keys = {
  all: ["admin"] as const,
  overview: ["admin", "overview"] as const,
  series: (metric: Metric, days: number) => ["admin", "series", metric, days] as const,
  users: (params: object) => ["admin", "users", params] as const,
  user: (id: string) => ["admin", "user", id] as const,
  foods: (params: object) => ["admin", "foods", params] as const,
  food: (id: string) => ["admin", "food", id] as const,
  exercises: (params: object) => ["admin", "exercises", params] as const,
  mealPlans: ["admin", "meal-plans"] as const,
  announcements: ["admin", "announcements"] as const,
  payments: (params: object) => ["admin", "payments", params] as const,
  subscriptions: (params: object) => ["admin", "subscriptions", params] as const,
  events: (params: object) => ["admin", "events", params] as const,
  audit: (params: object) => ["admin", "audit", params] as const,
  health: ["admin", "health"] as const,
};

/** Drops empty filters so they aren't sent as `?q=`. */
function clean<T extends object>(params: T): T {
  return Object.fromEntries(
    Object.entries(params).filter(([, v]) => v !== "" && v !== null && v !== undefined),
  ) as T;
}

export function useOverview() {
  return useQuery({
    queryKey: keys.overview,
    queryFn: () => unwrap(api.GET("/api/v1/admin/metrics/overview")),
  });
}

export function useSeries(metric: Metric, days: number) {
  return useQuery({
    queryKey: keys.series(metric, days),
    queryFn: () =>
      unwrap(api.GET("/api/v1/admin/metrics/timeseries", { params: { query: { metric, days } } })),
    placeholderData: keepPreviousData,
  });
}

type UserQuery = {
  q?: string;
  role?: Schemas["UserRole"];
  status?: Schemas["AccountStatus"];
  offset?: number;
};
export function useAdminUsers(params: UserQuery) {
  const query = clean(params);
  return useQuery({
    queryKey: keys.users(query),
    queryFn: () => unwrap(api.GET("/api/v1/admin/users", { params: { query: { ...query, limit: 25 } } })),
    placeholderData: keepPreviousData,
  });
}

export function useAdminUser(id: string) {
  return useQuery({
    queryKey: keys.user(id),
    queryFn: () => unwrap(api.GET("/api/v1/admin/users/{user_id}", { params: { path: { user_id: id } } })),
  });
}

export function useUpdateUser(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: Schemas["AdminUserUpdate"]) =>
      unwrap(api.PATCH("/api/v1/admin/users/{user_id}", { params: { path: { user_id: id } }, body })),
    onSuccess: (data) => {
      queryClient.setQueryData(keys.user(id), data);
      void queryClient.invalidateQueries({ queryKey: ["admin", "users"] });
    },
  });
}

type FoodQuery = {
  q?: string;
  source?: Schemas["FoodSource"];
  verified?: boolean;
  active?: boolean;
  offset?: number;
};
export function useAdminFoods(params: FoodQuery) {
  const query = clean(params);
  return useQuery({
    queryKey: keys.foods(query),
    queryFn: () => unwrap(api.GET("/api/v1/admin/foods", { params: { query: { ...query, limit: 25 } } })),
    placeholderData: keepPreviousData,
  });
}

export function useAdminFood(id: string) {
  return useQuery({
    queryKey: keys.food(id),
    queryFn: () => unwrap(api.GET("/api/v1/admin/foods/{food_id}", { params: { path: { food_id: id } } })),
  });
}

export function useFoodMutations() {
  const queryClient = useQueryClient();
  const refresh = (food?: Schemas["AdminFoodDetail"]) => {
    if (food) queryClient.setQueryData(keys.food(food.id), food);
    void queryClient.invalidateQueries({ queryKey: ["admin", "foods"] });
  };
  return {
    create: useMutation({
      mutationFn: (body: Schemas["AdminFoodCreate"]) => unwrap(api.POST("/api/v1/admin/foods", { body })),
      onSuccess: refresh,
    }),
    update: useMutation({
      mutationFn: ({ id, body }: { id: string; body: Schemas["AdminFoodUpdate"] }) =>
        unwrap(api.PATCH("/api/v1/admin/foods/{food_id}", { params: { path: { food_id: id } }, body })),
      onSuccess: refresh,
    }),
    verify: useMutation({
      mutationFn: ({ id, verified }: { id: string; verified: boolean }) =>
        unwrap(
          api.POST("/api/v1/admin/foods/{food_id}/verify", {
            params: { path: { food_id: id }, query: { verified } },
          }),
        ),
      onSuccess: refresh,
    }),
  };
}

export async function importFoods(file: File, dryRun: boolean) {
  const form = new FormData();
  form.append("file", file);
  return unwrap(
    api.POST("/api/v1/admin/foods/import", {
      params: { query: { dry_run: dryRun } },
      body: form as unknown as Schemas["Body_import_foods_api_v1_admin_foods_import_post"],
      bodySerializer: (body) => body as unknown as FormData,
    }),
  );
}

export function useAdminExercises(params: { q?: string; active?: boolean; offset?: number }) {
  const query = clean(params);
  return useQuery({
    queryKey: keys.exercises(query),
    queryFn: () => unwrap(api.GET("/api/v1/admin/exercises", { params: { query: { ...query, limit: 25 } } })),
    placeholderData: keepPreviousData,
  });
}

export function useExerciseMutations() {
  const queryClient = useQueryClient();
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["admin", "exercises"] });
  return {
    create: useMutation({
      mutationFn: (body: Schemas["AdminExerciseIn"]) => unwrap(api.POST("/api/v1/admin/exercises", { body })),
      onSuccess: refresh,
    }),
    update: useMutation({
      mutationFn: ({ id, body }: { id: string; body: Schemas["AdminExerciseUpdate"] }) =>
        unwrap(
          api.PATCH("/api/v1/admin/exercises/{exercise_id}", { params: { path: { exercise_id: id } }, body }),
        ),
      onSuccess: refresh,
    }),
  };
}

export function useAdminMealPlans() {
  return useQuery({ queryKey: keys.mealPlans, queryFn: () => unwrap(api.GET("/api/v1/admin/meal-plans")) });
}

export function useUpdateMealPlan() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ slug, body }: { slug: string; body: Schemas["AdminMealPlanUpdate"] }) =>
      unwrap(api.PATCH("/api/v1/admin/meal-plans/{slug}", { params: { path: { slug } }, body })),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.mealPlans }),
  });
}

export function useAdminAnnouncements() {
  return useQuery({
    queryKey: keys.announcements,
    queryFn: () => unwrap(api.GET("/api/v1/admin/announcements")),
  });
}

export function useAnnouncementMutations() {
  const queryClient = useQueryClient();
  const refresh = () => queryClient.invalidateQueries({ queryKey: keys.announcements });
  return {
    save: useMutation({
      mutationFn: ({ id, body }: { id?: string; body: Schemas["AnnouncementIn"] }) =>
        id
          ? unwrap(
              api.PUT("/api/v1/admin/announcements/{announcement_id}", {
                params: { path: { announcement_id: id } },
                body,
              }),
            )
          : unwrap(api.POST("/api/v1/admin/announcements", { body })),
      onSuccess: refresh,
    }),
    remove: useMutation({
      mutationFn: (id: string) =>
        unwrap(
          api.DELETE("/api/v1/admin/announcements/{announcement_id}", {
            params: { path: { announcement_id: id } },
          }),
        ),
      onSuccess: refresh,
    }),
  };
}

export function useAdminPayments(params: { status?: Schemas["PaymentStatus"]; offset?: number }) {
  const query = clean(params);
  return useQuery({
    queryKey: keys.payments(query),
    queryFn: () => unwrap(api.GET("/api/v1/admin/payments", { params: { query: { ...query, limit: 25 } } })),
    placeholderData: keepPreviousData,
  });
}

export function useAdminSubscriptions(params: { status?: Schemas["SubscriptionStatus"]; offset?: number }) {
  const query = clean(params);
  return useQuery({
    queryKey: keys.subscriptions(query),
    queryFn: () =>
      unwrap(api.GET("/api/v1/admin/subscriptions", { params: { query: { ...query, limit: 25 } } })),
    placeholderData: keepPreviousData,
  });
}

export function useAdminPaymentEvents(params: { failed_only?: boolean; offset?: number }) {
  const query = clean(params);
  return useQuery({
    queryKey: keys.events(query),
    queryFn: () =>
      unwrap(api.GET("/api/v1/admin/payment-events", { params: { query: { ...query, limit: 25 } } })),
    placeholderData: keepPreviousData,
  });
}

export function useAuditLogs(params: {
  action?: string;
  actor?: string;
  target_id?: string;
  offset?: number;
}) {
  const query = clean(params);
  return useQuery({
    queryKey: keys.audit(query),
    queryFn: () =>
      unwrap(api.GET("/api/v1/admin/audit-logs", { params: { query: { ...query, limit: 50 } } })),
    placeholderData: keepPreviousData,
  });
}

export function useSystemHealth() {
  return useQuery({
    queryKey: keys.health,
    queryFn: () => unwrap(api.GET("/api/v1/admin/system/health")),
    refetchInterval: 30_000,
  });
}

export function useAnnouncements() {
  return useQuery({
    queryKey: ["announcements"],
    queryFn: () => unwrap(api.GET("/api/v1/announcements")),
    staleTime: 10 * 60_000,
  });
}
