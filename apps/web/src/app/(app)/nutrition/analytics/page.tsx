"use client";

import { ChartLine, Crown } from "lucide-react";
import dynamic from "next/dynamic";
import { Suspense, useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { PremiumUpsell } from "@/components/premium/premium-gate";
import type { DailyPoint } from "@/components/nutrition/daily-bar-chart";
import { EmptyState, ErrorState, PageSkeleton } from "@/components/states";
import { Skeleton } from "@/components/ui/skeleton";
import { errorMessage, type Schemas } from "@/lib/api/client";
import { useNutritionAnalytics } from "@/lib/api/nutrition";
import { addDays } from "@/lib/dates";
import { useDiaryContext } from "@/lib/use-diary-context";
import { useEntitlement } from "@/lib/api/premium";
import { cn } from "@/lib/utils";

const DailyBarChart = dynamic(() => import("@/components/nutrition/daily-bar-chart"), {
  ssr: false,
  loading: () => <Skeleton className="h-[220px] w-full" />,
});

const RANGES = [
  { days: 7, label: "7 days" },
  { days: 30, label: "30 days" },
  { days: 90, label: "90 days" },
] as const;

const nf = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 });
const shortDay = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", timeZone: "UTC" });

function Analytics() {
  const { today } = useDiaryContext();
  const [days, setDays] = useState<(typeof RANGES)[number]["days"]>(7);
  const advanced = useEntitlement("advanced_analytics");
  const [upsell, setUpsell] = useState(false);
  const start = today ? addDays(today, -(days - 1)) : null;
  const analytics = useNutritionAnalytics(start, today);

  return (
    <>
      <PageHeader
        title="Nutrition trends"
        description="How your eating adds up over time. All values are estimates."
        actions={
          <div className="inline-flex rounded-lg border bg-surface p-1" role="group" aria-label="Time range">
            {RANGES.map((r) => (
              <button
                key={r.days}
                type="button"
                aria-pressed={days === r.days}
                onClick={() => {
                  if (r.days > 14 && !advanced.allowed) return setUpsell(true);
                  setUpsell(false);
                  setDays(r.days);
                }}
                className={cn(
                  "rounded-md px-3 py-1.5 text-sm",
                  days === r.days
                    ? "bg-primary font-semibold text-primary-foreground"
                    : "text-muted-foreground",
                )}
              >
                {r.label}
                {r.days > 14 && !advanced.allowed && !advanced.loading && (
                  <Crown className="ml-1 inline size-3.5 text-turmeric" aria-label="Premium" />
                )}
              </button>
            ))}
          </div>
        }
      />
      {upsell && (
        <PremiumUpsell
          className="mb-6"
          title="Longer trends with Premium"
          description="See 30 and 90 days of calories, protein and macro split to spot patterns a single week hides."
        />
      )}
      {analytics.isPending ? (
        <PageSkeleton label="Loading trends" />
      ) : analytics.error ? (
        <ErrorState message={errorMessage(analytics.error)} onRetry={() => analytics.refetch()} />
      ) : analytics.data.days_logged === 0 ? (
        <section className="rounded-xl border bg-card p-5">
          <EmptyState
            icon={ChartLine}
            title="No food logged in this period"
            description="Log your meals for a few days and your averages, targets and macro split appear here."
            action={{ label: "Log food", href: "/nutrition/add" }}
          />
        </section>
      ) : (
        <Report data={analytics.data} />
      )}
    </>
  );
}

function Report({ data }: { data: Schemas["NutritionAnalytics"] }) {
  const points = (
    key: "calories" | "protein_g",
    target: "target_calories" | "target_protein_g",
  ): DailyPoint[] =>
    data.days.map((d) => ({
      date: d.date,
      label: shortDay.format(new Date(`${d.date}T00:00:00Z`)),
      value: Math.round(d[key]),
      target: d[target] === null ? null : Math.round(d[target]!),
    }));
  const split = data.macro_split;

  return (
    <div className="grid gap-6">
      <dl className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Average calories" value={`${nf.format(data.average.calories)}`} unit="kcal / day" />
        <Stat label="Average protein" value={`${Math.round(data.average.protein_g)}`} unit="g / day" />
        <Stat label="Days logged" value={`${data.days_logged}`} unit={`of ${data.days.length}`} />
        <Stat
          label="Protein target reached"
          value={`${data.protein_target_days}`}
          unit={`of ${data.days_logged} logged ${data.days_logged === 1 ? "day" : "days"}`}
        />
      </dl>
      <p className="-mt-3 text-sm text-muted-foreground">Averages count only days with entries.</p>

      <section aria-labelledby="cal-heading" className="rounded-xl border bg-card p-4 md:p-5">
        <h2 id="cal-heading" className="text-2xl">
          Daily calories
        </h2>
        <p className="mb-3 text-sm text-muted-foreground">
          Bars show what you logged; dashed marks show your target. {data.calorie_target_days} of{" "}
          {data.days_logged} logged days landed within 10% of it.
        </p>
        <DailyBarChart
          data={points("calories", "target_calories")}
          unit="kcal"
          color="var(--chart-carbs)"
          name="Calories"
        />
      </section>

      <section aria-labelledby="protein-heading" className="rounded-xl border bg-card p-4 md:p-5">
        <h2 id="protein-heading" className="mb-3 text-2xl">
          Daily protein
        </h2>
        <DailyBarChart
          data={points("protein_g", "target_protein_g")}
          unit="g"
          color="var(--chart-protein)"
          name="Protein"
        />
      </section>

      <section aria-labelledby="split-heading" className="rounded-xl border bg-card p-4 md:p-5">
        <h2 id="split-heading" className="mb-1 text-2xl">
          Where your calories came from
        </h2>
        <p className="mb-4 text-sm text-muted-foreground">
          Share of calories from each macro over logged days.
        </p>
        <div className="flex h-4 gap-0.5 overflow-hidden rounded-full" aria-hidden>
          <span className="bg-chart-protein" style={{ width: `${split.protein}%` }} />
          <span className="bg-chart-carbs" style={{ width: `${split.carbs}%` }} />
          <span className="bg-chart-fat" style={{ width: `${split.fat}%` }} />
        </div>
        <ul className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-sm">
          {(
            [
              ["Protein", split.protein, "bg-chart-protein"],
              ["Carbs", split.carbs, "bg-chart-carbs"],
              ["Fat", split.fat, "bg-chart-fat"],
            ] as const
          ).map(([label, pct, color]) => (
            <li key={label} className="flex items-center gap-2">
              <span className={cn("size-2.5 rounded-sm", color)} aria-hidden />
              {label} <span className="numeric text-base">{pct}%</span>
            </li>
          ))}
        </ul>
      </section>

      <details className="rounded-xl border bg-card p-4">
        <summary className="cursor-pointer font-semibold">Show as table</summary>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-sm">
            <caption className="sr-only">Daily totals</caption>
            <thead className="text-left text-muted-foreground">
              <tr>
                <th scope="col" className="py-1 pr-4 font-semibold">
                  Day
                </th>
                <th scope="col" className="py-1 pr-4 text-right font-semibold">
                  Calories
                </th>
                <th scope="col" className="py-1 pr-4 text-right font-semibold">
                  Target
                </th>
                <th scope="col" className="py-1 pr-4 text-right font-semibold">
                  Protein (g)
                </th>
                <th scope="col" className="py-1 pr-4 text-right font-semibold">
                  Carbs (g)
                </th>
                <th scope="col" className="py-1 text-right font-semibold">
                  Fat (g)
                </th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {data.days.map((d) => (
                <tr key={d.date}>
                  <th scope="row" className="py-1 pr-4 text-left font-normal">
                    {shortDay.format(new Date(`${d.date}T00:00:00Z`))}
                  </th>
                  <td className="py-1 pr-4 text-right numeric">{nf.format(d.calories)}</td>
                  <td className="py-1 pr-4 text-right text-muted-foreground">
                    {d.target_calories === null ? "–" : nf.format(d.target_calories)}
                  </td>
                  <td className="py-1 pr-4 text-right numeric">{Math.round(d.protein_g)}</td>
                  <td className="py-1 pr-4 text-right numeric">{Math.round(d.carbs_g)}</td>
                  <td className="py-1 text-right numeric">{Math.round(d.fat_g)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </div>
  );
}

function Stat({ label, value, unit }: { label: string; value: string; unit: string }) {
  return (
    <div className="rounded-xl border bg-card p-4">
      <dt className="text-sm text-muted-foreground">{label}</dt>
      <dd>
        <span className="numeric text-3xl">{value}</span>{" "}
        <span className="text-sm text-muted-foreground">{unit}</span>
      </dd>
    </div>
  );
}

export default function NutritionAnalyticsPage() {
  return (
    <Suspense fallback={<PageSkeleton label="Loading trends" />}>
      <Analytics />
    </Suspense>
  );
}
