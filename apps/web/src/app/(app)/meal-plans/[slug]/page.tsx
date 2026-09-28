"use client";

import { ArrowLeft, Check, Loader2 } from "lucide-react";
import Link from "next/link";
import { use, useState } from "react";
import { toast } from "sonner";

import { DayMeals } from "@/components/meal-plans/day-meals";
import { PremiumUpsell } from "@/components/premium/premium-gate";
import { ErrorState, PageSkeleton } from "@/components/states";
import { Button } from "@/components/ui/button";
import { ApiError, errorMessage } from "@/lib/api/client";
import { useEntitlement, useFollowing, useMealPlan, useMealPlanActions } from "@/lib/api/premium";
import { cn } from "@/lib/utils";

const nf = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 });

export default function MealPlanPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = use(params);
  const plan = useMealPlan(slug);
  const following = useFollowing();
  const premium = useEntitlement("meal_plans");
  const actions = useMealPlanActions();
  const [dayIndex, setDayIndex] = useState(0);

  const back = (
    <Link href="/meal-plans" className="flex items-center gap-1 text-sm text-primary">
      <ArrowLeft className="size-4" aria-hidden /> All meal plans
    </Link>
  );

  if (plan.isPending) return <PageSkeleton label="Loading meal plan" />;
  if (plan.error) {
    if (plan.error instanceof ApiError && plan.error.code === "PREMIUM_REQUIRED") {
      return (
        <div className="grid gap-4">
          {back}
          <PremiumUpsell
            title="This plan is part of Premium"
            description="Premium unlocks every Indian meal plan, lets you follow one, swap foods you don't have and log a planned meal to your diary in one tap."
          />
        </div>
      );
    }
    return <ErrorState message={errorMessage(plan.error)} onRetry={() => plan.refetch()} />;
  }

  const { plan: summary, days } = plan.data;
  const isFollowing = following.data?.detail.plan.slug === slug;
  const day = days[dayIndex];

  async function follow() {
    try {
      await actions.follow.mutateAsync(slug);
      toast.success(`Following ${summary.name}`);
    } catch (e) {
      toast.error(errorMessage(e));
    }
  }

  return (
    <div className="grid gap-6">
      {back}
      <header className="grid gap-2">
        <h1 className="text-3xl md:text-4xl">{summary.name}</h1>
        <p className="max-w-prose text-muted-foreground">{summary.description}</p>
        <p>
          About <span className="numeric text-lg">{nf.format(summary.average.calories)}</span> kcal,{" "}
          {nf.format(summary.average.protein_g)} g protein, {nf.format(summary.average.carbs_g)} g carbs and{" "}
          {nf.format(summary.average.fat_g)} g fat a day, on average.
        </p>
        <div className="flex flex-wrap gap-2">
          {isFollowing ? (
            <p className="flex items-center gap-2 font-semibold text-primary">
              <Check className="size-5" aria-hidden /> You&apos;re following this plan
            </p>
          ) : premium.allowed ? (
            <Button onClick={follow} disabled={actions.follow.isPending}>
              {actions.follow.isPending && <Loader2 className="animate-spin" aria-hidden />}
              Follow this plan
            </Button>
          ) : (
            <Link href="/premium" className="font-semibold text-primary underline underline-offset-4">
              Follow plans with Premium
            </Link>
          )}
        </div>
      </header>

      <div className="-mx-4 overflow-x-auto px-4 md:mx-0 md:px-0">
        <div className="inline-flex rounded-lg border bg-surface p-1" role="tablist" aria-label="Plan day">
          {days.map((d) => (
            <button
              key={d.day_index}
              type="button"
              role="tab"
              aria-selected={dayIndex === d.day_index}
              aria-controls="plan-day"
              onClick={() => setDayIndex(d.day_index)}
              className={cn(
                "rounded-md px-3 py-1.5 text-sm whitespace-nowrap",
                dayIndex === d.day_index
                  ? "bg-primary font-semibold text-primary-foreground"
                  : "text-muted-foreground",
              )}
            >
              Day {d.day_index + 1}
            </button>
          ))}
        </div>
      </div>
      <div id="plan-day" role="tabpanel" aria-label={`Day ${dayIndex + 1}`}>
        <DayMeals day={day} />
      </div>
    </div>
  );
}
