"use client";

import dynamic from "next/dynamic";
import { useState } from "react";

import { money, Stat } from "@/components/admin/admin-ui";
import { RangeToggle } from "@/components/progress/range-toggle";
import { ErrorState, PageSkeleton } from "@/components/states";
import { Skeleton } from "@/components/ui/skeleton";
import { type Metric, useOverview, useSeries } from "@/lib/api/admin";
import { errorMessage } from "@/lib/api/client";
import { cn } from "@/lib/utils";

const DailyBarChart = dynamic(() => import("@/components/nutrition/daily-bar-chart"), {
  ssr: false,
  loading: () => <Skeleton className="h-[220px] w-full" />,
});

const METRICS: { value: Metric; label: string; unit: string }[] = [
  { value: "signups", label: "Sign-ups", unit: "people" },
  { value: "active_users", label: "Active people", unit: "people" },
  { value: "food_logs", label: "Food entries", unit: "entries" },
  { value: "workouts", label: "Workouts", unit: "workouts" },
  { value: "scans", label: "Meal scans", unit: "scans" },
  { value: "revenue", label: "Revenue", unit: "₹" },
];
const RANGES = [
  { value: 14, label: "14 days" },
  { value: 30, label: "30 days" },
  { value: 90, label: "90 days" },
] as const;
const nf = new Intl.NumberFormat("en-IN");
const day = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", timeZone: "UTC" });

export default function AdminOverviewPage() {
  const overview = useOverview();
  const [metric, setMetric] = useState<Metric>("signups");
  const [days, setDays] = useState<(typeof RANGES)[number]["value"]>(30);
  const series = useSeries(metric, days);
  const current = METRICS.find((m) => m.value === metric)!;

  if (overview.isPending) return <PageSkeleton label="Loading metrics" />;
  if (overview.error)
    return <ErrorState message={errorMessage(overview.error)} onRetry={() => overview.refetch()} />;
  const o = overview.data;

  return (
    <div className="grid gap-8">
      <section aria-labelledby="people-heading" className="grid gap-3">
        <h2 id="people-heading" className="text-2xl">
          People
        </h2>
        <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Stat
            label="Accounts"
            value={nf.format(o.users_total)}
            note={`${nf.format(o.users_verified)} verified`}
          />
          <Stat
            label="New"
            value={nf.format(o.new_users_7d)}
            note={`this week, ${nf.format(o.new_users_30d)} in 30 days`}
          />
          <Stat
            label="Active today"
            value={nf.format(o.active_1d)}
            note={`${nf.format(o.active_7d)} this week, ${nf.format(o.active_30d)} in 30 days`}
          />
          <Stat
            label="Premium"
            value={nf.format(o.premium_active)}
            note={`${o.conversion_pct}% of verified accounts`}
          />
        </dl>
      </section>

      <section aria-labelledby="money-heading" className="grid gap-3">
        <h2 id="money-heading" className="text-2xl">
          Revenue and usage
        </h2>
        <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Stat
            label="Monthly recurring revenue"
            value={money(o.mrr_minor, o.currency)}
            note="Yearly plans spread over 12 months"
          />
          <Stat label="Collected, 30 days" value={money(o.revenue_30d_minor, o.currency)} />
          <Stat
            label="Food entries, 7 days"
            value={nf.format(o.food_logs_7d)}
            note={`${nf.format(o.workouts_7d)} workouts`}
          />
          <Stat
            label="AI, 7 days"
            value={nf.format(o.scans_7d + o.coach_messages_7d)}
            note={`${nf.format(o.scans_7d)} scans, ${nf.format(o.coach_messages_7d)} coach messages; $${o.ai_cost_30d_usd} in 30 days`}
          />
        </dl>
        <p className="text-sm text-muted-foreground">
          Active means someone logged food, a workout or a weigh-in, or used an AI feature.
        </p>
      </section>

      <section aria-labelledby="trend-heading" className="grid gap-3 rounded-xl border bg-card p-4 md:p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 id="trend-heading" className="text-2xl">
            {current.label} per day
          </h2>
          <RangeToggle options={RANGES} value={days} onChange={setDays} label="Chart range" />
        </div>
        <div className="flex flex-wrap gap-2" role="group" aria-label="Metric">
          {METRICS.map((m) => (
            <button
              key={m.value}
              type="button"
              aria-pressed={metric === m.value}
              onClick={() => setMetric(m.value)}
              className={cn(
                "rounded-full border px-3 py-1 text-sm",
                metric === m.value ? "border-primary bg-accent font-semibold" : "text-muted-foreground",
              )}
            >
              {m.label}
            </button>
          ))}
        </div>
        {series.data ? (
          <DailyBarChart
            data={series.data.points.map((p) => ({
              date: p.date,
              label: day.format(new Date(`${p.date}T00:00:00Z`)),
              value: p.value,
              target: null,
            }))}
            unit={current.unit}
            color="var(--chart-protein)"
            name={current.label}
          />
        ) : (
          <Skeleton className="h-[220px] w-full" />
        )}
      </section>
    </div>
  );
}
