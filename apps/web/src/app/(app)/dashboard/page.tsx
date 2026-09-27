"use client";

import { Dumbbell, Flame, Lightbulb, Soup, Trophy } from "lucide-react";
import Link from "next/link";

import { NutritionSummary } from "@/components/nutrition/nutrition-summary";
import { EmptyState, ErrorState, PageSkeleton } from "@/components/states";
import { buttonVariants } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { errorMessage } from "@/lib/api/client";
import { useDiary } from "@/lib/api/nutrition";
import { useMe, useMetrics } from "@/lib/api/queries";
import { hourIn, todayIn } from "@/lib/dates";
import { mealForHour, mealLabel, type MealType } from "@/lib/meals";
import { formatWeight, type UnitSystem } from "@/lib/units";
import { cn } from "@/lib/utils";

function greeting(hour: number): string {
  if (hour < 5) return "Up late";
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
}

export default function DashboardPage() {
  const me = useMe();
  const metrics = useMetrics();
  const timezone = me.data?.profile?.timezone ?? "Asia/Kolkata";
  const today = me.data ? todayIn(timezone) : null;
  const diary = useDiary(today);

  if (me.isPending) return <PageSkeleton label="Loading your dashboard" />;
  if (me.error) return <ErrorState message={errorMessage(me.error)} onRetry={() => me.refetch()} />;

  const { user, profile } = me.data;
  const units = (profile?.unit_system ?? "metric") as UnitSystem;
  const hour = hourIn(timezone);
  const nextMeal = mealForHour(hour);
  const label = new Intl.DateTimeFormat("en-IN", {
    weekday: "long",
    day: "numeric",
    month: "long",
    timeZone: timezone,
  }).format(new Date());
  const firstName = user.name?.split(" ")[0];
  const loggedMeals = diary.data?.meals.filter((m) => m.entries.length > 0) ?? [];

  return (
    <div className="grid gap-6">
      <header className="grid gap-0.5">
        <p className="text-muted-foreground">{label}</p>
        <h1 className="text-4xl md:text-5xl">
          {greeting(hour)}
          {firstName ? `, ${firstName}` : ""}
        </h1>
      </header>

      {diary.isPending ? (
        <Skeleton className="h-64 rounded-2xl" />
      ) : diary.error ? (
        <ErrorState message={errorMessage(diary.error)} onRetry={() => diary.refetch()} />
      ) : diary.data.targets ? (
        <NutritionSummary
          totals={diary.data.totals}
          targets={diary.data.targets}
          footer={
            <Link
              href={`/nutrition/add?meal=${nextMeal}`}
              className={cn(
                buttonVariants({ size: "lg" }),
                "mt-1 bg-white text-leaf hover:bg-white/90 dark:bg-leaf dark:text-primary-foreground",
              )}
            >
              <Soup aria-hidden /> Log {mealLabel(nextMeal).toLowerCase()}
            </Link>
          }
        />
      ) : (
        <section className="rounded-2xl border bg-card p-6">
          <EmptyState
            title="Set your daily targets"
            description="Targets turn your food log into something useful: calories and macros to aim for each day."
            action={{ label: "Set targets", href: "/settings/goals" }}
          />
        </section>
      )}

      <div className="grid gap-4 md:grid-cols-2">
        <section aria-labelledby="meals-heading" className="rounded-xl border bg-card p-5">
          <div className="mb-3 flex items-baseline justify-between gap-3">
            <h2 id="meals-heading" className="text-2xl">
              Today&apos;s meals
            </h2>
            {loggedMeals.length > 0 && (
              <Link
                href="/nutrition"
                className="text-sm font-semibold text-primary underline-offset-4 hover:underline"
              >
                Open diary
              </Link>
            )}
          </div>
          {loggedMeals.length > 0 ? (
            <ul className="grid gap-2">
              {loggedMeals.map((m) => (
                <li key={m.meal_type} className="flex items-baseline justify-between gap-3">
                  <span className="min-w-0">
                    <span className="font-semibold">{mealLabel(m.meal_type as MealType)}</span>{" "}
                    <span className="text-sm text-muted-foreground">
                      {m.entries
                        .map((e) => e.food_name)
                        .slice(0, 3)
                        .join(", ")}
                      {m.entries.length > 3 ? ` and ${m.entries.length - 3} more` : ""}
                    </span>
                  </span>
                  <span className="shrink-0 numeric">{Math.round(m.totals.calories)} kcal</span>
                </li>
              ))}
            </ul>
          ) : (
            <EmptyState
              icon={Soup}
              title="Nothing logged yet today"
              description="Log your first meal to start filling your ring. Foods you log appear under Recent for one-tap logging."
              action={{
                label: `Log ${mealLabel(nextMeal).toLowerCase()}`,
                href: `/nutrition/add?meal=${nextMeal}`,
              }}
            />
          )}
        </section>

        <section aria-labelledby="workout-heading" className="rounded-xl border bg-card p-5">
          <h2 id="workout-heading" className="mb-3 text-2xl">
            Today&apos;s workout
          </h2>
          <EmptyState
            icon={Dumbbell}
            title="No workout plan yet"
            description={`You said you train ${profile?.workout_days_per_week ?? 3} days a week. Pick a split and today's session appears here.`}
            action={{ label: "Choose a plan", href: "/workouts/plans" }}
          />
        </section>

        <section aria-labelledby="body-heading" className="rounded-xl border bg-card p-5">
          <h2 id="body-heading" className="mb-3 text-2xl">
            Body
          </h2>
          {profile ? (
            <dl className="grid grid-cols-3 gap-3">
              <div>
                <dt className="text-sm text-muted-foreground">Weight</dt>
                <dd className="numeric text-2xl">{formatWeight(Number(profile.weight_kg), units)}</dd>
              </div>
              <div>
                <dt className="text-sm text-muted-foreground">BMI (estimate)</dt>
                <dd className="numeric text-2xl">{metrics.data ? metrics.data.bmi.bmi : "–"}</dd>
              </div>
              <div>
                <dt className="text-sm text-muted-foreground">Daily burn (est.)</dt>
                <dd className="numeric text-2xl">
                  {metrics.data ? metrics.data.tdee.tdee.toLocaleString("en-IN") : "–"}
                </dd>
              </div>
            </dl>
          ) : null}
          <p className="mt-3 text-sm text-muted-foreground">
            Log your weight regularly to see a trend line here.{" "}
            <Link href="/progress/weight" className="font-semibold text-primary underline underline-offset-4">
              Log weight
            </Link>
          </p>
        </section>

        <section aria-labelledby="streaks-heading" className="rounded-xl border bg-card p-5">
          <h2 id="streaks-heading" className="mb-3 text-2xl">
            Streaks and records
          </h2>
          <ul className="grid gap-3">
            <li className="flex items-center gap-3">
              <Flame className="size-5 text-turmeric" aria-hidden />
              <span>
                <span className="numeric text-xl">{diary.data?.logging_streak ?? 0}</span> day food logging
                streak
              </span>
            </li>
            <li className="flex items-center gap-3">
              <Dumbbell className="size-5 text-primary" aria-hidden />
              <span className="text-muted-foreground">
                Workout streaks start with your first logged workout.
              </span>
            </li>
            <li className="flex items-center gap-3">
              <Trophy className="size-5 text-brinjal" aria-hidden />
              <span className="text-muted-foreground">Personal records appear after your first workout.</span>
            </li>
          </ul>
        </section>
      </div>

      <section aria-labelledby="insights-heading" className="rounded-xl border border-dashed p-5">
        <h2 id="insights-heading" className="mb-2 flex items-center gap-2 text-2xl">
          <Lightbulb className="size-5 text-turmeric" aria-hidden /> Insights
        </h2>
        <p className="text-muted-foreground">
          After a few days of logging, patterns show up here, like how often you hit your protein target.{" "}
          <Link
            href="/nutrition/analytics"
            className="font-semibold text-primary underline underline-offset-4"
          >
            See nutrition trends
          </Link>
        </p>
      </section>
    </div>
  );
}
