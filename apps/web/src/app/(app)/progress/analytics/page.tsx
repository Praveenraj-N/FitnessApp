"use client";

import { ChartLine, Dumbbell } from "lucide-react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { PremiumGate } from "@/components/premium/premium-gate";
import type { DailyPoint } from "@/components/nutrition/daily-bar-chart";
import { RangeToggle } from "@/components/progress/range-toggle";
import { EmptyState, ErrorState } from "@/components/states";
import { Skeleton } from "@/components/ui/skeleton";
import { errorMessage, type Schemas } from "@/lib/api/client";
import { useNutritionAnalytics } from "@/lib/api/nutrition";
import { useProgressSummary, useTrainingAnalytics } from "@/lib/api/progress";
import { addDays } from "@/lib/dates";
import { describeRate, FIELD_LABELS, formatMeasurement, type MeasurementField } from "@/lib/progress";
import type { UnitSystem } from "@/lib/units";
import { useEntitlement } from "@/lib/api/premium";
import { useProgressContext } from "@/lib/use-progress-context";

const chartLoading = () => <Skeleton className="h-[220px] w-full" />;
const DailyBarChart = dynamic(() => import("@/components/nutrition/daily-bar-chart"), {
  ssr: false,
  loading: chartLoading,
});
const ProgressLineChart = dynamic(() => import("@/components/workout/progress-line-chart"), {
  ssr: false,
  loading: chartLoading,
});

const WEEK_RANGES = [
  { value: 8, label: "8 weeks" },
  { value: 12, label: "12 weeks" },
  { value: 26, label: "6 months" },
] as const;
type Weeks = (typeof WEEK_RANGES)[number]["value"];

const nf = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 });
const shortDay = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", timeZone: "UTC" });
const fmtDay = (iso: string) => shortDay.format(new Date(`${iso}T00:00:00Z`));

export default function ProgressAnalyticsPage() {
  const { units, today } = useProgressContext();
  const [weeks, setWeeks] = useState<Weeks>(12);

  return (
    <>
      <PageHeader
        title="Progress trends"
        description="Your body, training and eating side by side, so you can see what's working."
      />
      <div className="grid gap-10">
        <BodySection units={units} />
        <PremiumGate
          feature="advanced_analytics"
          title="Training trends with Premium"
          description="See workouts per week against your target, weekly volume, sets for each muscle and estimated strength on your main lifts."
        >
          <TrainingSection weeks={weeks} setWeeks={setWeeks} />
        </PremiumGate>
        {today && <NutritionSection today={today} />}
      </div>
    </>
  );
}

function SectionHeading({ id, title, action }: { id: string; title: string; action?: React.ReactNode }) {
  return (
    <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
      <h2 id={id} className="text-3xl">
        {title}
      </h2>
      {action}
    </div>
  );
}

function Stat({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <div className="rounded-xl border bg-card p-4">
      <dt className="text-sm text-muted-foreground">{label}</dt>
      <dd className="numeric text-2xl">{value}</dd>
      {note && <dd className="text-sm text-muted-foreground">{note}</dd>}
    </div>
  );
}

function BodySection({ units }: { units: UnitSystem }) {
  const summary = useProgressSummary();
  const link = (
    <Link
      href="/progress/weight"
      className="text-sm font-semibold text-primary underline-offset-4 hover:underline"
    >
      Weight details
    </Link>
  );
  return (
    <section aria-labelledby="body-heading">
      <SectionHeading id="body-heading" title="Body" action={link} />
      {summary.isPending ? (
        <Skeleton className="h-28 rounded-xl" />
      ) : summary.error ? (
        <ErrorState message={errorMessage(summary.error)} onRetry={() => summary.refetch()} />
      ) : summary.data.entries_count === 0 ? (
        <div className="rounded-xl border bg-card p-5">
          <EmptyState
            icon={ChartLine}
            title="No weigh-ins or measurements yet"
            description="Log your weight a few times a week and your trend shows up here."
            action={{ label: "Log weight", href: "/progress/weight" }}
          />
        </div>
      ) : (
        <BodyStats data={summary.data} units={units} />
      )}
    </section>
  );
}

function BodyStats({ data, units }: { data: Schemas["ProgressSummary"]; units: UnitSystem }) {
  const w = data.weight;
  const rate = describeRate(w.weekly_rate_kg, w.trend_kg, units);
  return (
    <dl className="grid grid-cols-2 gap-3 md:grid-cols-4">
      <Stat
        label="Trend weight"
        value={w.trend_kg === null ? "–" : formatMeasurement("weight_kg", w.trend_kg, units)}
        note={
          w.change_kg === null
            ? undefined
            : `${formatMeasurement("weight_kg", w.change_kg, units, { signed: true })} in 90 days`
        }
      />
      <Stat
        label="Weekly rate"
        value={rate?.short ?? "–"}
        note={rate ? "A week, over the last 4 weeks" : "Needs a week of weigh-ins"}
      />
      {data.measurements.slice(0, 2).map((m) => {
        const field = m.field as MeasurementField;
        return (
          <Stat
            key={m.field}
            label={FIELD_LABELS[field]}
            value={formatMeasurement(field, m.latest, units)}
            note={
              m.change_30d === null
                ? "Too new for a 30-day change"
                : `${formatMeasurement(field, m.change_30d, units, { signed: true })} over 30 days`
            }
          />
        );
      })}
      {data.measurements.length < 2 && <Stat label="Progress photos" value={String(data.photos_count)} />}
    </dl>
  );
}

function TrainingSection({ weeks, setWeeks }: { weeks: Weeks; setWeeks: (w: Weeks) => void }) {
  const training = useTrainingAnalytics(weeks);
  return (
    <section aria-labelledby="training-heading">
      <SectionHeading
        id="training-heading"
        title="Training"
        action={
          <RangeToggle options={WEEK_RANGES} value={weeks} onChange={setWeeks} label="Training range" />
        }
      />
      {training.isPending ? (
        <Skeleton className="h-64 rounded-xl" />
      ) : training.error ? (
        <ErrorState message={errorMessage(training.error)} onRetry={() => training.refetch()} />
      ) : training.data.weeks.every((w) => w.workouts === 0) ? (
        <div className="rounded-xl border bg-card p-5">
          <EmptyState
            icon={Dumbbell}
            title="No workouts in this period"
            description="Finish a workout and your weekly sessions, volume and strength trends appear here."
            action={{ label: "Today's workout", href: "/workouts/today" }}
          />
        </div>
      ) : (
        <TrainingReport data={training.data} />
      )}
    </section>
  );
}

function TrainingReport({ data }: { data: Schemas["WorkoutAnalytics"] }) {
  const total = data.weeks.reduce((n, w) => n + w.workouts, 0);
  const volume = data.weeks.reduce((n, w) => n + w.volume_kg, 0);
  const completedWeeks = data.weeks.length - 1; // the current week is still in progress
  const perWeek = (key: "workouts" | "volume_kg", target: number | null): DailyPoint[] =>
    data.weeks.map((w) => ({
      date: w.week_start,
      label: fmtDay(w.week_start),
      value: Math.round(w[key]),
      target,
    }));
  const maxSets = Math.max(1, ...data.muscle_groups.map((m) => m.sets));

  return (
    <div className="grid gap-6">
      <dl className="grid grid-cols-2 gap-3 md:grid-cols-3">
        <Stat
          label="Workouts"
          value={String(total)}
          note={`${(total / data.weeks.length).toFixed(1)} a week on average`}
        />
        <Stat
          label="Weeks on target"
          value={`${data.weeks_on_target} of ${completedWeeks}`}
          note={`${data.weekly_target} or more workouts, not counting this week`}
        />
        <Stat label="Volume lifted" value={`${nf.format(volume)} kg`} note="Working sets, weight × reps" />
      </dl>

      <div className="grid gap-6 xl:grid-cols-2">
        <section aria-labelledby="weekly-heading" className="rounded-xl border bg-card p-4 md:p-5">
          <h3 id="weekly-heading" className="text-2xl">
            Workouts per week
          </h3>
          <p className="mb-3 text-sm text-muted-foreground">Dashed marks show your weekly target.</p>
          <DailyBarChart
            data={perWeek("workouts", data.weekly_target)}
            unit="workouts"
            color="var(--chart-protein)"
            name="Workouts"
          />
        </section>
        <section aria-labelledby="volume-heading" className="rounded-xl border bg-card p-4 md:p-5">
          <h3 id="volume-heading" className="text-2xl">
            Weekly volume
          </h3>
          <p className="mb-3 text-sm text-muted-foreground">Total kilograms moved in working sets.</p>
          <DailyBarChart data={perWeek("volume_kg", null)} unit="kg" color="var(--chart-fat)" name="Volume" />
        </section>
      </div>

      {data.muscle_groups.length > 0 && (
        <section aria-labelledby="muscles-heading" className="rounded-xl border bg-card p-4 md:p-5">
          <h3 id="muscles-heading" className="text-2xl">
            Sets by muscle
          </h3>
          <p className="mb-4 text-sm text-muted-foreground">
            Working sets where it was the main muscle, over the whole period.
          </p>
          <ul className="grid gap-2.5">
            {data.muscle_groups.map((m) => (
              <li
                key={m.slug}
                className="grid grid-cols-[7rem_1fr_2.5rem] items-center gap-3 text-sm sm:grid-cols-[9rem_1fr_3rem]"
              >
                <span className="truncate">{m.name}</span>
                <span className="h-3 overflow-hidden rounded-full bg-muted" aria-hidden>
                  <span
                    className="block h-full rounded-full bg-chart-protein"
                    style={{ width: `${(m.sets / maxSets) * 100}%` }}
                  />
                </span>
                <span className="text-right numeric text-base">{m.sets}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {data.top_lifts.length > 0 && (
        <section aria-labelledby="lifts-heading">
          <h3 id="lifts-heading" className="text-2xl">
            Strength on your main lifts
          </h3>
          <p className="mb-3 text-sm text-muted-foreground">
            Estimated one-rep max from your best set each session. It&apos;s an estimate, not a test.
          </p>
          <div className="grid gap-4 lg:grid-cols-3">
            {data.top_lifts.map((lift) => {
              const first = lift.points[0]?.est_1rm;
              const last = lift.points.at(-1)?.est_1rm;
              return (
                <section
                  key={lift.exercise.id}
                  aria-label={lift.exercise.name}
                  className="rounded-xl border bg-card p-4"
                >
                  <div className="mb-2 flex items-baseline justify-between gap-2">
                    <Link
                      href={`/workouts/exercises/${lift.exercise.slug}`}
                      className="font-semibold hover:underline"
                    >
                      {lift.exercise.name}
                    </Link>
                    {first !== undefined && last !== undefined && (
                      <span className="text-sm text-muted-foreground">
                        <span className="numeric text-base text-foreground">{last} kg</span>
                        {lift.points.length > 1 &&
                          ` (${last - first >= 0 ? "+" : "−"}${Math.abs(Math.round((last - first) * 10) / 10)})`}
                      </span>
                    )}
                  </div>
                  <ProgressLineChart
                    data={lift.points.map((p) => ({ label: fmtDay(p.date), value: p.est_1rm }))}
                    unit="kg"
                  />
                </section>
              );
            })}
          </div>
        </section>
      )}
    </div>
  );
}

function NutritionSection({ today }: { today: string }) {
  // Free accounts get 14 days of nutrition trends; Premium gets 30.
  const advanced = useEntitlement("advanced_analytics");
  const period = advanced.allowed ? 30 : 14;
  const nutrition = useNutritionAnalytics(
    advanced.loading ? null : addDays(today, -(period - 1)),
    advanced.loading ? null : today,
  );
  const link = (
    <Link
      href="/nutrition/analytics"
      className="text-sm font-semibold text-primary underline-offset-4 hover:underline"
    >
      Nutrition details
    </Link>
  );
  const d = nutrition.data;
  return (
    <section aria-labelledby="nutrition-heading">
      <SectionHeading id="nutrition-heading" title={`Eating, last ${period} days`} action={link} />
      {nutrition.isPending ? (
        <Skeleton className="h-28 rounded-xl" />
      ) : nutrition.error ? (
        <ErrorState message={errorMessage(nutrition.error)} onRetry={() => nutrition.refetch()} />
      ) : !d || d.days_logged === 0 ? (
        <div className="rounded-xl border bg-card p-5">
          <EmptyState
            title={`No food logged in the last ${period} days`}
            description="Log meals for a few days to see your averages next to your weight trend."
            action={{ label: "Log food", href: "/nutrition/add" }}
          />
        </div>
      ) : (
        <dl className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Stat
            label="Average calories"
            value={`${nf.format(d.average.calories)} kcal`}
            note="On logged days"
          />
          <Stat
            label="Average protein"
            value={`${Math.round(d.average.protein_g)} g`}
            note="On logged days"
          />
          <Stat label="Days logged" value={`${d.days_logged} of ${period}`} />
          <Stat label="Protein target reached" value={`${d.protein_target_days} days`} />
        </dl>
      )}
    </section>
  );
}
