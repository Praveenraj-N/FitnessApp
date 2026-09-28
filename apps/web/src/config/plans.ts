/**
 * Plans for the marketing pages, read from the API's `plans` table (GET /billing/plans) so a
 * price is only ever set in one place. Marketing copy (names and summaries) lives here.
 */
export type PlanCode = "free" | "premium";

export interface Plan {
  code: PlanCode;
  name: string;
  summary: string;
  monthlyPriceInr: number | null;
  yearlyPriceInr: number | null;
  features: string[];
}

interface ApiPlans {
  free_features: string[];
  plans: {
    code: string;
    price_minor: number;
    interval: "month" | "year";
    features: { code: string; label: string }[];
  }[];
}

const API = process.env.API_INTERNAL_URL ?? "http://localhost:8000";

/** Plans with live prices, or null when the API can't be reached (pages then omit prices). */
export async function getPlans(): Promise<Plan[] | null> {
  let data: ApiPlans;
  try {
    const response = await fetch(`${API}/api/v1/billing/plans`, { next: { revalidate: 300 } });
    if (!response.ok) return null;
    data = ((await response.json()) as { data: ApiPlans }).data;
  } catch {
    return null;
  }
  const monthly = data.plans.find((p) => p.interval === "month");
  const yearly = data.plans.find((p) => p.interval === "year");
  const premiumFeatures = (monthly ?? yearly)?.features.map((f) => f.label) ?? [];
  return [
    {
      code: "free",
      name: "Free",
      summary: "Everything you need to log food and training.",
      monthlyPriceInr: 0,
      yearlyPriceInr: null,
      features: data.free_features,
    },
    {
      code: "premium",
      name: "Premium",
      summary: "For people who want the app to do more of the thinking.",
      monthlyPriceInr: monthly ? monthly.price_minor / 100 : null,
      yearlyPriceInr: yearly ? yearly.price_minor / 100 : null,
      features: ["Everything in Free", ...premiumFeatures],
    },
  ];
}

export function formatInr(amount: number): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(amount);
}
