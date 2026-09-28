"use client";

import {
  AlertTriangle,
  Coffee,
  Dumbbell,
  Flame,
  Lightbulb,
  Megaphone,
  Play,
  Soup,
  Sparkles,
  Trophy,
} from "lucide-react";
import Link from "next/link";

import { NutritionSummary } from "@/components/nutrition/nutrition-summary";
import { EmptyState, ErrorState, PageSkeleton } from "@/components/states";
import { Button, buttonVariants } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useAnnouncements } from "@/lib/api/admin";
import { useInsights } from "@/lib/api/ai";
import { errorMessage } from "@/lib/api/client";
import { useDiary } from "@/lib/api/nutrition";
import { useMe, useMetrics } from "@/lib/api/queries";
import { PR_LABELS, recordValue, useToday, WEEKDAYS } from "@/lib/api/workouts";
import { useStartWorkout } from "@/lib/workouts/use-start-workout";
import { hourIn, todayIn } from "@/lib/dates";
import { mealForHour, mealLabel, type MealType } from "@/lib/meals";
import { useWeightSeries } from "@/lib/api/progress";
import { describeRate, formatMeasurement } from "@/lib/progress";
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
  const workouts = useToday();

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

      <Announcements />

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

        <TodayWorkoutCard />

        <BodyCard
          units={units}
          weightKg={profile ? Number(profile.weight_kg) : null}
          bmi={metrics.data?.bmi.bmi}
        />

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
              <span>
                <span className="numeric text-xl">{workouts.data?.week.completed ?? 0}</span> of{" "}
                {workouts.data?.week.target ?? profile?.workout_days_per_week ?? 3} workouts this week
                {workouts.data && workouts.data.week.streak_weeks > 0
                  ? `, ${workouts.data.week.streak_weeks}-week streak`
                  : ""}
              </span>
            </li>
            {workouts.data?.recent_records.length ? (
              workouts.data.recent_records.map((r) => (
                <li
                  key={`${r.session_id}-${r.exercise_id}-${r.record_type}`}
                  className="flex items-center gap-3"
                >
                  <Trophy className="size-5 shrink-0 text-brinjal" aria-hidden />
                  <span>
                    <span className="font-semibold">{r.exercise_name}</span>{" "}
                    <span className="text-sm text-muted-foreground">
                      {PR_LABELS[r.record_type].toLowerCase()}: {recordValue(r)}
                    </span>
                  </span>
                </li>
              ))
            ) : (
              <li className="flex items-center gap-3">
                <Trophy className="size-5 text-brinjal" aria-hidden />
                <span className="text-muted-foreground">
                  Personal records appear when you beat a best from an earlier workout.
                </span>
              </li>
            )}
          </ul>
        </section>
      </div>

      <InsightsCard />
    </div>
  );
}

function TodayWorkoutCard() {
  const today = useToday();
  const start = useStartWorkout();
  const t = today.data;
  const trainingDay = t?.day && !t.day.is_rest_day && t.day.exercises.length > 0;

  return (
    <section aria-labelledby="workout-heading" className="rounded-xl border bg-card p-5">
      <h2 id="workout-heading" className="mb-3 text-2xl">
        Today&apos;s workout
      </h2>
      {today.isPending ? (
        <Skeleton className="h-24" />
      ) : !t ? (
        <p className="text-sm text-muted-foreground">Your workout didn&apos;t load.</p>
      ) : t.active_session ? (
        <div className="grid gap-3">
          <p>
            <span className="font-semibold">{t.active_session.name}</span> is in progress with{" "}
            {t.active_session.sets_count} sets logged.
          </p>
          <Link
            href={`/workouts/session/${t.active_session.id}`}
            className={cn(buttonVariants(), "justify-self-start")}
          >
            Resume workout
          </Link>
        </div>
      ) : !t.plan ? (
        <EmptyState
          icon={Dumbbell}
          title="No workout plan yet"
          description="Pick a weekly split and today's session appears here, with suggested weights."
          action={{ label: "Choose a plan", href: "/workouts/plans" }}
        />
      ) : trainingDay ? (
        <div className="grid gap-3">
          <p>
            <span className="font-semibold">{t.day!.name}</span>{" "}
            <span className="text-sm text-muted-foreground">
              {t.day!.exercises.map((e) => e.exercise.name).join(", ")}
            </span>
          </p>
          {t.completed_today.length > 0 ? (
            <p className="text-sm text-primary">Done for today. Nice work.</p>
          ) : (
            <Button
              className="justify-self-start"
              onClick={() => start.mutate({ planDayId: t.day!.id })}
              disabled={start.isPending}
            >
              <Play aria-hidden /> Start workout
            </Button>
          )}
        </div>
      ) : (
        <EmptyState
          icon={Coffee}
          title={`Rest day (${WEEKDAYS[t.weekday]})`}
          description="Recovery is part of training. You can still start a workout from your plan."
          action={{ label: "See today's options", href: "/workouts/today" }}
        />
      )}
    </section>
  );
}

function BodyCard({ units, weightKg, bmi }: { units: UnitSystem; weightKg: number | null; bmi?: number }) {
  const series = useWeightSeries(30);
  const w = series.data;
  const hasTrend = !!w && w.trend_kg !== null;
  const rate = w ? describeRate(w.weekly_rate_kg, w.trend_kg, units) : null;

  return (
    <section aria-labelledby="body-heading" className="rounded-xl border bg-card p-5">
      <div className="mb-3 flex items-baseline justify-between gap-3">
        <h2 id="body-heading" className="text-2xl">
          Body
        </h2>
        <Link
          href="/progress/weight"
          className="text-sm font-semibold text-primary underline-offset-4 hover:underline"
        >
          Log weight
        </Link>
      </div>
      <dl className="grid grid-cols-3 gap-3">
        <div>
          <dt className="text-sm text-muted-foreground">{hasTrend ? "Trend weight" : "Weight"}</dt>
          <dd className="numeric text-2xl">
            {hasTrend
              ? formatMeasurement("weight_kg", w.trend_kg!, units)
              : weightKg !== null
                ? formatWeight(weightKg, units)
                : "–"}
          </dd>
        </div>
        <div>
          <dt className="text-sm text-muted-foreground">Change a week</dt>
          <dd className="numeric text-2xl">{rate?.short ?? "–"}</dd>
        </div>
        <div>
          <dt className="text-sm text-muted-foreground">BMI (estimate)</dt>
          <dd className="numeric text-2xl">{bmi ?? "–"}</dd>
        </div>
      </dl>
      {series.isPending ? null : !hasTrend ? (
        <p className="mt-3 text-sm text-muted-foreground">
          Log your weight a few mornings a week and a 7-day trend replaces day-to-day swings here.
        </p>
      ) : !rate ? (
        <p className="mt-3 text-sm text-muted-foreground">
          Your weekly rate appears after a week of weigh-ins.
        </p>
      ) : null}
    </section>
  );
}

const INSIGHT_STYLE = {
  attention: { icon: AlertTriangle, className: "text-chili" },
  suggestion: { icon: Lightbulb, className: "text-turmeric" },
  positive: { icon: Sparkles, className: "text-primary" },
} as const;

function InsightsCard() {
  const insights = useInsights();
  return (
    <section aria-labelledby="insights-heading" className="rounded-xl border bg-card p-5">
      <div className="mb-3 flex items-baseline justify-between gap-3">
        <h2 id="insights-heading" className="flex items-center gap-2 text-2xl">
          <Lightbulb className="size-5 text-turmeric" aria-hidden /> Insights
        </h2>
        <Link href="/coach" className="text-sm font-semibold text-primary underline-offset-4 hover:underline">
          Ask FitCoach
        </Link>
      </div>
      {insights.isPending ? (
        <Skeleton className="h-20" />
      ) : !insights.data?.length ? (
        <p className="text-muted-foreground">
          After a few days of logging food and workouts, patterns show up here, like how often you hit your
          protein target.
        </p>
      ) : (
        <ul className="grid gap-4 md:grid-cols-2">
          {insights.data.map((i) => {
            const style = INSIGHT_STYLE[i.kind];
            return (
              <li key={i.id} className="flex gap-3">
                <style.icon className={cn("mt-0.5 size-5 shrink-0", style.className)} aria-hidden />
                <div className="grid gap-0.5">
                  <p className="font-semibold">{i.title}</p>
                  <p className="text-sm text-muted-foreground">{i.body}</p>
                  {i.link && (
                    <Link
                      href={i.link}
                      className="text-sm font-semibold text-primary underline-offset-4 hover:underline"
                    >
                      See details
                    </Link>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

function Announcements() {
  const notes = useAnnouncements();
  if (!notes.data?.length) return null;
  return (
    <section aria-label="Announcements" className="grid gap-2">
      {notes.data.map((a) => (
        <div key={a.id} className="flex gap-3 rounded-xl border border-brinjal/30 bg-brinjal/5 p-4">
          <Megaphone className="mt-0.5 size-5 shrink-0 text-brinjal" aria-hidden />
          <div className="grid gap-0.5">
            <p className="font-semibold">{a.title}</p>
            <p className="text-sm">{a.body}</p>
            {a.link_href && a.link_label && (
              <Link
                href={a.link_href}
                className="text-sm font-semibold text-primary underline-offset-4 hover:underline"
              >
                {a.link_label}
              </Link>
            )}
          </div>
        </div>
      ))}
    </section>
  );
}
