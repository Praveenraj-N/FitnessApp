"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, ApiError, authedFetch, type Schemas, unwrap } from "./client";
import { nutritionKeys } from "./nutrition";

export type BillingStatus = Schemas["BillingStatus"];
export type Plan = Schemas["BillingPlanOut"];
export type Entitlement = "ai_food_scan" | "ai_coach" | "advanced_analytics" | "meal_plans" | "reports";

export const premiumKeys = {
  plans: ["billing", "plans"] as const,
  status: ["billing", "status"] as const,
  payments: ["billing", "payments"] as const,
  mealPlans: (diet: string | null) => ["meal-plans", "list", diet] as const,
  mealPlan: (slug: string) => ["meal-plans", "plan", slug] as const,
  following: ["meal-plans", "following"] as const,
  reports: ["reports"] as const,
};

export function formatMoney(minor: number, currency = "INR"): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency,
    maximumFractionDigits: minor % 100 === 0 ? 0 : 2,
  }).format(minor / 100);
}

// --- Billing ----------------------------------------------------------------------------------

export function usePlans() {
  return useQuery({
    queryKey: premiumKeys.plans,
    queryFn: () => unwrap(api.GET("/api/v1/billing/plans")),
    staleTime: 10 * 60_000,
  });
}

export function useBilling(options: { poll?: boolean } = {}) {
  return useQuery({
    queryKey: premiumKeys.status,
    queryFn: () => unwrap(api.GET("/api/v1/billing/subscription")),
    // While a payment is being confirmed, check every 2 seconds.
    refetchInterval: (query) => (options.poll || query.state.data?.activating ? 2000 : false),
  });
}

/** What the UI shows. The server enforces every premium route regardless. */
export function useEntitlement(feature: Entitlement): { allowed: boolean; loading: boolean } {
  const billing = useBilling();
  return {
    allowed: billing.data?.entitlements.includes(feature) ?? false,
    loading: billing.isPending,
  };
}

export function usePayments() {
  return useQuery({
    queryKey: premiumKeys.payments,
    queryFn: () => unwrap(api.GET("/api/v1/billing/payments")),
  });
}

export function useInvalidateBilling() {
  const queryClient = useQueryClient();
  return () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: ["billing"] }),
      queryClient.invalidateQueries({ queryKey: ["meal-plans"] }),
      queryClient.invalidateQueries({ queryKey: ["ai"] }),
    ]);
}

export function useCancelSubscription() {
  const invalidate = useInvalidateBilling();
  return useMutation({
    mutationFn: () => unwrap(api.POST("/api/v1/billing/cancel")),
    onSuccess: invalidate,
  });
}

interface RazorpayResponse {
  razorpay_payment_id: string;
  razorpay_subscription_id: string;
  razorpay_signature: string;
}

interface RazorpayInstance {
  open(): void;
  on(event: "payment.failed", handler: (response: { error?: { description?: string } }) => void): void;
}

declare global {
  interface Window {
    Razorpay?: new (options: Record<string, unknown>) => RazorpayInstance;
  }
}

let checkoutScript: Promise<void> | null = null;

function loadRazorpay(): Promise<void> {
  if (window.Razorpay) return Promise.resolve();
  checkoutScript ??= new Promise<void>((resolve, reject) => {
    const script = document.createElement("script");
    script.src = "https://checkout.razorpay.com/v1/checkout.js";
    script.async = true;
    script.onload = () => resolve();
    script.onerror = () => {
      checkoutScript = null;
      reject(new ApiError(0, "CHECKOUT_UNAVAILABLE", "The payment page didn't load. Check your connection."));
    };
    document.head.append(script);
  });
  return checkoutScript;
}

export async function startCheckout(planCode: string) {
  return unwrap(api.POST("/api/v1/billing/checkout", { body: { plan_code: planCode } }));
}

/**
 * Opens Razorpay Checkout and resolves with its signed result once the person pays.
 * Rejects if they close it or the payment fails.
 */
export async function payWithRazorpay(checkout: Schemas["CheckoutOut"]): Promise<RazorpayResponse> {
  await loadRazorpay();
  return new Promise((resolve, reject) => {
    const instance = new window.Razorpay!({
      key: checkout.key_id,
      subscription_id: checkout.subscription_id,
      name: checkout.name,
      description: checkout.description,
      prefill: { email: checkout.prefill_email, name: checkout.prefill_name ?? undefined },
      theme: { color: "#1f5135" },
      handler: (response: RazorpayResponse) => resolve(response),
      modal: { ondismiss: () => reject(new ApiError(0, "CHECKOUT_CLOSED", "Payment cancelled.")) },
    });
    instance.on("payment.failed", (response) =>
      reject(
        new ApiError(0, "PAYMENT_FAILED", response.error?.description ?? "The payment didn't go through."),
      ),
    );
    instance.open();
  });
}

/** Test mode only: what Razorpay Checkout would return, signed by the mock provider. */
export async function payWithMock(subscriptionId: string): Promise<RazorpayResponse> {
  const data = await unwrap(
    api.POST("/api/v1/billing/mock/complete", { body: { subscription_id: subscriptionId } }),
  );
  return data as unknown as RazorpayResponse;
}

export async function verifyCheckout(result: RazorpayResponse) {
  return unwrap(api.POST("/api/v1/billing/verify", { body: result }));
}

export async function downloadFile(path: string, fallbackName: string): Promise<void> {
  const response = await authedFetch(path);
  if (!response.ok)
    throw new ApiError(response.status, "DOWNLOAD_FAILED", "The file couldn't be downloaded.");
  const name =
    /filename="([^"]+)"/.exec(response.headers.get("content-disposition") ?? "")?.[1] ?? fallbackName;
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  document.body.append(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

// --- Meal plans -------------------------------------------------------------------------------

export function useMealPlans(diet: Schemas["DietType"] | null) {
  return useQuery({
    queryKey: premiumKeys.mealPlans(diet),
    queryFn: () => unwrap(api.GET("/api/v1/meal-plans", { params: { query: diet ? { diet } : {} } })),
  });
}

export function useMealPlan(slug: string) {
  return useQuery({
    queryKey: premiumKeys.mealPlan(slug),
    queryFn: () => unwrap(api.GET("/api/v1/meal-plans/{slug}", { params: { path: { slug } } })),
    retry: (count, error) => !(error instanceof ApiError && error.status === 403) && count < 2,
  });
}

export function useFollowing() {
  return useQuery({
    queryKey: premiumKeys.following,
    queryFn: () => unwrap(api.GET("/api/v1/meal-plans/following")),
  });
}

export function useMealPlanActions() {
  const queryClient = useQueryClient();
  const setFollowing = (data: Schemas["FollowingOut"]) =>
    queryClient.setQueryData(premiumKeys.following, data);
  return {
    follow: useMutation({
      mutationFn: (slug: string) =>
        unwrap(api.POST("/api/v1/meal-plans/{slug}/follow", { params: { path: { slug } } })),
      onSuccess: setFollowing,
    }),
    unfollow: useMutation({
      mutationFn: (id: string) =>
        unwrap(
          api.DELETE("/api/v1/meal-plans/following/{following_id}", {
            params: { path: { following_id: id } },
          }),
        ),
      onSuccess: () => queryClient.setQueryData(premiumKeys.following, null),
    }),
    swap: useMutation({
      mutationFn: ({ id, itemId, body }: { id: string; itemId: string; body: Schemas["SubstitutionIn"] }) =>
        unwrap(
          api.PUT("/api/v1/meal-plans/following/{following_id}/substitutions/{item_id}", {
            params: { path: { following_id: id, item_id: itemId } },
            body,
          }),
        ),
      onSuccess: setFollowing,
    }),
    undoSwap: useMutation({
      mutationFn: ({ id, itemId }: { id: string; itemId: string }) =>
        unwrap(
          api.DELETE("/api/v1/meal-plans/following/{following_id}/substitutions/{item_id}", {
            params: { path: { following_id: id, item_id: itemId } },
          }),
        ),
      onSuccess: setFollowing,
    }),
    log: useMutation({
      mutationFn: ({ id, body }: { id: string; body: Schemas["LogPlannedMeal"] }) =>
        unwrap(
          api.POST("/api/v1/meal-plans/following/{following_id}/log", {
            params: { path: { following_id: id } },
            body,
          }),
        ),
      onSuccess: () => queryClient.invalidateQueries({ queryKey: nutritionKeys.all }),
    }),
  };
}

// --- Reports ----------------------------------------------------------------------------------

export function useReports() {
  return useQuery({
    queryKey: premiumKeys.reports,
    queryFn: () => unwrap(api.GET("/api/v1/reports")),
    refetchInterval: (query) =>
      query.state.data?.some((r) => r.status === "pending" || r.status === "running") ? 1500 : false,
  });
}

export function useCreateReport() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: Schemas["ReportCreate"]) => unwrap(api.POST("/api/v1/reports", { body })),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: premiumKeys.reports }),
  });
}
