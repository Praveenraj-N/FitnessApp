/**
 * Single source for plan names, prices and features until billing ships (Phase 7), when this
 * moves to the API's `plans` table (GET /billing/plans). Nothing else may hard-code a price.
 *
 * Prices are placeholders chosen for layout; set real prices before launch.
 */
export type PlanCode = "free" | "premium";

export interface Plan {
  code: PlanCode;
  name: string;
  summary: string;
  monthlyPriceInr: number;
  yearlyPriceInr: number | null;
  features: string[];
}

export const plans: Plan[] = [
  {
    code: "free",
    name: "Free",
    summary: "Everything you need to log food and training.",
    monthlyPriceInr: 0,
    yearlyPriceInr: null,
    features: [
      "Calorie and macro tracking",
      "Food search with Indian dishes",
      "Workout logging with sets, reps and weight",
      "Personal records and training volume",
      "BMI, BMR and TDEE estimates",
      "Weight and measurement history",
    ],
  },
  {
    code: "premium",
    name: "Premium",
    summary: "For people who want the app to do more of the thinking.",
    monthlyPriceInr: 199,
    yearlyPriceInr: 1499,
    features: [
      "Everything in Free",
      "Scan a meal photo to log it",
      "FitCoach AI, answering from your own data",
      "Advanced nutrition and strength analytics",
      "Personalised meal plans",
      "Weekly and monthly progress reports",
    ],
  },
];

export function formatInr(amount: number): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(amount);
}
