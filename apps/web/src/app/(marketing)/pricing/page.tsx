import { Check } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";

import { buttonVariants } from "@/components/ui/button";
import { formatInr, getPlans } from "@/config/plans";
import { cn } from "@/lib/utils";

export const metadata: Metadata = { title: "Pricing" };

export default async function PricingPage() {
  const plans = await getPlans();
  return (
    <div className="mx-auto max-w-5xl px-4 py-12 md:px-8 md:py-20">
      <h1 className="text-5xl md:text-6xl">Pricing</h1>
      <p className="mt-4 max-w-2xl text-lg text-muted-foreground">
        Tracking food and training is free. Premium adds the features that cost us real money to run, like
        photo scanning and the AI coach.
      </p>

      {plans === null && (
        <p className="mt-8 rounded-lg border bg-card p-4">
          Prices couldn&apos;t be loaded just now. Refresh the page to try again.
        </p>
      )}
      <div className="mt-12 grid gap-4 md:grid-cols-2">
        {(plans ?? []).map((plan) => {
          const premium = plan.code === "premium";
          const yearlySaving =
            plan.yearlyPriceInr !== null && plan.monthlyPriceInr !== null
              ? plan.monthlyPriceInr * 12 - plan.yearlyPriceInr
              : 0;
          return (
            <section
              key={plan.code}
              aria-labelledby={`plan-${plan.code}`}
              className={cn(
                "grid content-start gap-5 rounded-2xl p-6 md:p-8",
                premium
                  ? "bg-leaf text-primary-foreground dark:bg-leaf-soft dark:text-foreground"
                  : "border bg-card",
              )}
            >
              <div className="grid gap-1">
                <h2 id={`plan-${plan.code}`} className="text-3xl">
                  {plan.name}
                </h2>
                <p className={premium ? "opacity-85" : "text-muted-foreground"}>{plan.summary}</p>
              </div>
              <div>
                <p className="numeric text-5xl">
                  {plan.monthlyPriceInr === 0 ? "₹0" : formatInr(plan.monthlyPriceInr ?? 0)}
                  <span className="ml-1 font-sans text-base font-normal opacity-80">per month</span>
                </p>
                {plan.yearlyPriceInr !== null && yearlySaving > 0 && (
                  <p className="mt-1 text-sm opacity-85">
                    or {formatInr(plan.yearlyPriceInr)} a year (save {formatInr(yearlySaving)})
                  </p>
                )}
              </div>
              <ul className="grid gap-2">
                {plan.features.map((feature) => (
                  <li key={feature} className="flex gap-2.5">
                    <Check className="mt-0.5 size-5 shrink-0" aria-hidden />
                    {feature}
                  </li>
                ))}
              </ul>
              <Link
                href="/register"
                className={cn(
                  buttonVariants({ size: "lg", variant: premium ? "secondary" : "default" }),
                  premium && "bg-white text-leaf hover:bg-white/90 dark:bg-leaf dark:text-primary-foreground",
                )}
              >
                {premium ? "Start free, upgrade later" : "Create a free account"}
              </Link>
            </section>
          );
        })}
      </div>

      <div className="mt-12 grid max-w-2xl gap-3 text-muted-foreground">
        <p>
          Prices are in Indian rupees. Payments are handled by Razorpay, a licensed payment provider; FitTrack
          never sees your card or UPI details.
        </p>
        <p>You can cancel Premium at any time and keep it until the end of the period you paid for.</p>
      </div>
    </div>
  );
}
