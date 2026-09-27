"use client";

import { Dumbbell, Flame, Lightbulb, Scale, Soup, Trophy } from "lucide-react";
import Link from "next/link";

import { MacroProgressBar } from "@/components/nutrition/macro-progress-bar";
import { CalorieRing } from "@/components/nutrition/calorie-ring";
import { EmptyState, ErrorState, PageSkeleton } from "@/components/states";
import { buttonVariants } from "@/components/ui/button";
import { errorMessage } from "@/lib/api/client";
import { useMe, useMetrics } from "@/lib/api/queries";
import { formatWeight, type UnitSystem } from "@/lib/units";
import { cn } from "@/lib/utils";

function greeting(hour: number): string {
  if (hour < 5) return "Up late";
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
}

function todayIn(timezone: string) {
  const now = new Date();
  const hour = Number(
    new Intl.DateTimeFormat("en-GB", { hour: "numeric", hour12: false, timeZone: timezone }).format(now),
  );
  const label = new Intl.DateTimeFormat("en-IN", {
    weekday: "long",
    day: "numeric",
    month: "long",
    timeZone: timezone,
  }).format(now);
  return { hour, label };
}

export default function DashboardPage() {
  const me = useMe();
  const metrics = useMetrics();

  if (me.isPending) return <PageSkeleton label="Loading your dashboard" />;
  if (me.error) return <ErrorState message={errorMessage(me.error)} onRetry={() => me.refetch()} />;

  const { user, profile, current_goal: goal } = me.data;
  const timezone = profile?.timezone ?? "UTC";
  const units = (profile?.unit_system ?? "metric") as UnitSystem;
  const { hour, label } = todayIn(timezone);
  const firstName = user.name?.split(" ")[0];

  // Food logging arrives in Phase 3; until then today's intake is genuinely zero.
  const eaten = { calories: 0, protein: 0, carbs: 0, fat: 0 };

  return (
    <div className="grid gap-6">
      <header className="grid gap-0.5">
        <p className="text-muted-foreground">{label}</p>
        <h1 className="text-4xl md:text-5xl">
          {greeting(hour)}
          {firstName ? `, ${firstName}` : ""}
        </h1>
      </header>

      {goal ? (
        <section
          aria-labelledby="today-heading"
          className="grid gap-6 rounded-2xl bg-leaf p-5 text-primary-foreground md:grid-cols-[auto_1fr] md:items-center md:gap-10 md:p-8 dark:bg-leaf-soft dark:text-foreground"
        >
          <h2 id="today-heading" className="sr-only">
            Today&apos;s targets
          </h2>
          <div className="flex items-center gap-5 md:block">
            <CalorieRing consumed={eaten.calories} target={goal.target_calories} inverted />
            <dl className="grid gap-2 md:mt-4 md:grid-cols-2 md:gap-6">
              <div>
                <dt className="text-sm opacity-80">Eaten</dt>
                <dd className="numeric text-2xl">{eaten.calories}</dd>
              </div>
              <div>
                <dt className="text-sm opacity-80">Target</dt>
                <dd className="numeric text-2xl">{goal.target_calories.toLocaleString("en-IN")}</dd>
              </div>
            </dl>
          </div>
          <div className="grid gap-4">
            <MacroProgressBar
              macro="protein"
              consumed={eaten.protein}
              target={Number(goal.protein_g)}
              inverted
            />
            <MacroProgressBar macro="carbs" consumed={eaten.carbs} target={Number(goal.carbs_g)} inverted />
            <MacroProgressBar macro="fat" consumed={eaten.fat} target={Number(goal.fat_g)} inverted />
            <Link
              href="/nutrition/add"
              className={cn(
                buttonVariants({ size: "lg" }),
                "mt-1 bg-white text-leaf hover:bg-white/90 dark:bg-leaf dark:text-primary-foreground",
              )}
            >
              <Soup aria-hidden /> Log food
            </Link>
          </div>
        </section>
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
          <h2 id="meals-heading" className="mb-3 text-2xl">
            Today&apos;s meals
          </h2>
          <EmptyState
            icon={Soup}
            title="Nothing logged yet today"
            description="Log breakfast to start filling your ring. Recent foods will show up here for one-tap logging."
            action={{ label: "Log breakfast", href: "/nutrition/add" }}
          />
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
                <span className="numeric text-xl">0</span> day food logging streak
              </span>
            </li>
            <li className="flex items-center gap-3">
              <Dumbbell className="size-5 text-primary" aria-hidden />
              <span>
                <span className="numeric text-xl">0</span> workouts this week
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
          After a few days of logging, patterns show up here, like how often you hit your protein target or
          how your leg press is trending.
        </p>
      </section>

      {!profile && (
        <p className="flex items-center gap-2 text-sm text-muted-foreground">
          <Scale className="size-4" aria-hidden /> Add your profile to see body estimates.
        </p>
      )}
    </div>
  );
}
