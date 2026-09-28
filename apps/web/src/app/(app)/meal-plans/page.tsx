"use client";

import { Crown, Salad } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { FollowingToday } from "@/components/meal-plans/following-today";
import { EmptyState, ErrorState, PageSkeleton } from "@/components/states";
import { errorMessage, type Schemas } from "@/lib/api/client";
import { useFollowing, useMealPlans } from "@/lib/api/premium";
import { cn } from "@/lib/utils";

const DIETS: { value: Schemas["DietType"] | null; label: string }[] = [
  { value: null, label: "All" },
  { value: "veg", label: "Vegetarian" },
  { value: "egg", label: "Eggetarian" },
  { value: "non_veg", label: "Non-veg" },
  { value: "vegan", label: "Vegan" },
];
const nf = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 });

export default function MealPlansPage() {
  const [diet, setDiet] = useState<Schemas["DietType"] | null>(null);
  const plans = useMealPlans(diet);
  const following = useFollowing();

  return (
    <div className="grid gap-8">
      <PageHeader
        title="Meal plans"
        description="Indian meal plans built from foods in the FitTrack database. Every number is calculated for the portion shown; compare the day's total with your own target."
      />

      {following.data && <FollowingToday following={following.data} />}

      <section aria-labelledby="plans-heading" className="grid gap-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 id="plans-heading" className="text-2xl">
            {following.data ? "Other plans" : "Choose a plan"}
          </h2>
          <div
            className="inline-flex flex-wrap rounded-lg border bg-surface p-1"
            role="group"
            aria-label="Diet"
          >
            {DIETS.map((d) => (
              <button
                key={d.label}
                type="button"
                aria-pressed={diet === d.value}
                onClick={() => setDiet(d.value)}
                className={cn(
                  "rounded-md px-3 py-1.5 text-sm",
                  diet === d.value
                    ? "bg-primary font-semibold text-primary-foreground"
                    : "text-muted-foreground",
                )}
              >
                {d.label}
              </button>
            ))}
          </div>
        </div>
        {plans.isPending ? (
          <PageSkeleton label="Loading meal plans" />
        ) : plans.error ? (
          <ErrorState message={errorMessage(plans.error)} onRetry={() => plans.refetch()} />
        ) : plans.data.length === 0 ? (
          <EmptyState icon={Salad} title="No plans for this diet yet" description="Try another filter." />
        ) : (
          <ul className="grid gap-4 md:grid-cols-2">
            {plans.data
              .filter((p) => p.slug !== following.data?.detail.plan.slug)
              .map((p) => (
                <li key={p.slug}>
                  <Link
                    href={`/meal-plans/${p.slug}`}
                    className="grid h-full gap-2 rounded-xl border bg-card p-5 hover:border-primary focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none"
                  >
                    <span className="flex items-start justify-between gap-3">
                      <span className="text-xl font-semibold">{p.name}</span>
                      {p.locked ? (
                        <span className="flex shrink-0 items-center gap-1 rounded-full bg-turmeric-soft px-2 py-0.5 text-xs font-semibold text-ink">
                          <Crown className="size-3.5" aria-hidden /> Premium
                        </span>
                      ) : !p.is_premium ? (
                        <span className="shrink-0 rounded-full bg-leaf-soft px-2 py-0.5 text-xs font-semibold text-ink">
                          Free to view
                        </span>
                      ) : null}
                    </span>
                    <span className="text-muted-foreground">{p.description}</span>
                    <span className="text-sm">
                      About <span className="numeric text-base">{nf.format(p.average.calories)}</span> kcal
                      and {nf.format(p.average.protein_g)} g protein a day
                    </span>
                  </Link>
                </li>
              ))}
          </ul>
        )}
      </section>
      <p className="text-sm text-muted-foreground">
        These are general examples for healthy adults, not medical diets. If you have a medical condition, are
        pregnant or have an eating disorder, follow your doctor or dietitian&apos;s advice.
      </p>
    </div>
  );
}
