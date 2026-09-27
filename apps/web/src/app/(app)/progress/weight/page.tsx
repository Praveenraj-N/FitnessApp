"use client";

import { Info, Scale, Trash2 } from "lucide-react";
import dynamic from "next/dynamic";
import { useState } from "react";
import { toast } from "sonner";

import { Field, fieldAria, FormAlert, SubmitButton } from "@/components/forms/field";
import { PageHeader } from "@/components/layout/page-header";
import { RangeToggle } from "@/components/progress/range-toggle";
import type { WeightChartPoint } from "@/components/progress/weight-chart";
import { EmptyState, ErrorState, PageSkeleton } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { errorMessage, type Schemas } from "@/lib/api/client";
import {
  useClearMeasurement,
  useMeasurements,
  useSaveMeasurement,
  useWeightSeries,
} from "@/lib/api/progress";
import { addDays, dayLabel } from "@/lib/dates";
import {
  boundsError,
  describeRate,
  formatMeasurement,
  fromDisplayWeight,
  parseOptional,
  toDisplayWeight,
  weightUnit,
} from "@/lib/progress";
import type { UnitSystem } from "@/lib/units";
import { useProgressContext } from "@/lib/use-progress-context";

const WeightChart = dynamic(() => import("@/components/progress/weight-chart"), {
  ssr: false,
  loading: () => <Skeleton className="h-[260px] w-full" />,
});

const RANGES = [
  { value: 30, label: "30 days" },
  { value: 90, label: "90 days" },
  { value: 180, label: "6 months" },
  { value: 365, label: "1 year" },
] as const;
type Range = (typeof RANGES)[number]["value"];

const shortDay = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", timeZone: "UTC" });
const fmtDay = (iso: string) => shortDay.format(new Date(`${iso}T00:00:00Z`));
const daysBetween = (a: string, b: string) => Math.round((Date.parse(b) - Date.parse(a)) / 86_400_000);

export default function WeightPage() {
  const { units, today } = useProgressContext();
  const [days, setDays] = useState<Range>(90);
  const series = useWeightSeries(days);

  return (
    <>
      <PageHeader
        title="Weight"
        description="Day-to-day weight swings with water, salt and meal timing. The 7-day trend shows where you're really heading."
        actions={<RangeToggle options={RANGES} value={days} onChange={setDays} />}
      />
      {/* Phone order: log, trend, recent. Desktop: trend on the left, both cards on the right. */}
      <div className="grid gap-6 lg:grid-cols-[1fr_20rem] lg:grid-rows-[auto_1fr]">
        {today && (
          <div className="lg:col-start-2 lg:row-start-1">
            <LogWeightForm units={units} today={today} lastKg={series.data?.latest_kg ?? null} />
          </div>
        )}
        <div className="grid content-start gap-6 lg:col-start-1 lg:row-span-2 lg:row-start-1">
          {series.isPending || !today ? (
            <PageSkeleton label="Loading your weight trend" />
          ) : series.error ? (
            <ErrorState message={errorMessage(series.error)} onRetry={() => series.refetch()} />
          ) : series.data.points.length === 0 ? (
            <section className="rounded-xl border bg-card p-5">
              <EmptyState
                icon={Scale}
                title={`No weigh-ins in the last ${RANGES.find((r) => r.value === days)!.label}`}
                description="Log your weight a few mornings a week, before breakfast. After a week your trend line appears here."
              />
            </section>
          ) : (
            <Trend data={series.data} units={units} today={today} days={days} />
          )}
        </div>
        {today && (
          <div className="lg:col-start-2 lg:row-start-2">
            <RecentWeighIns units={units} today={today} />
          </div>
        )}
      </div>
    </>
  );
}

function Trend({
  data,
  units,
  today,
  days,
}: {
  data: Schemas["WeightSeries"];
  units: UnitSystem;
  today: string;
  days: number;
}) {
  const unit = weightUnit(units);
  const start = addDays(today, -(days - 1));
  const points: WeightChartPoint[] = data.points.map((p) => ({
    x: daysBetween(start, p.date),
    label: fmtDay(p.date),
    weight: toDisplayWeight(p.weight_kg, units),
    trend: toDisplayWeight(p.trend_kg, units),
  }));
  const span = days - 1;
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => {
    const x = Math.round(span * f);
    return { x, label: fmtDay(addDays(start, x)) };
  });
  const rate = describeRate(data.weekly_rate_kg, data.trend_kg, units);
  const target = data.target_weight_kg !== null ? toDisplayWeight(data.target_weight_kg, units) : null;

  return (
    <>
      <dl className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat
          label="Trend weight"
          value={formatMeasurement("weight_kg", data.trend_kg!, units)}
          note={`Last weighed ${dayLabel(data.latest_on!, today).toLowerCase()}`}
        />
        <Stat
          label={`Change, ${RANGES.find((r) => r.value === days)!.label}`}
          value={
            data.change_kg === null
              ? "–"
              : formatMeasurement("weight_kg", data.change_kg, units, { signed: true })
          }
          note="Trend to trend"
        />
        <Stat
          label="Weekly rate"
          value={rate?.short ?? "–"}
          note={rate ? "A week, over the last 4 weeks" : "Needs a week of weigh-ins"}
        />
        <Stat
          label="Target"
          value={target === null ? "–" : `${target} ${unit}`}
          note={
            target === null
              ? "Not set"
              : `${formatMeasurement("weight_kg", Math.abs(data.trend_kg! - data.target_weight_kg!), units)} to go`
          }
        />
      </dl>

      {rate?.fast && (
        <p className="flex gap-2 rounded-xl border border-turmeric/50 bg-turmeric-soft p-4 text-sm">
          <Info className="mt-0.5 size-4 shrink-0" aria-hidden />
          <span>
            You&apos;re losing more than 1% of your body weight a week. If that isn&apos;t planned, or you
            feel unwell, check in with a doctor or registered dietitian.
          </span>
        </p>
      )}

      <section aria-labelledby="trend-heading" className="rounded-xl border bg-card p-4 md:p-5">
        <div className="mb-3 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
          <h2 id="trend-heading" className="text-2xl">
            Weight trend
          </h2>
          <ul className="flex gap-4 text-sm" aria-label="Legend">
            <li className="flex items-center gap-2">
              <span className="size-2.5 rounded-full bg-chart-target opacity-60" aria-hidden /> Weigh-ins
            </li>
            <li className="flex items-center gap-2">
              <span className="h-0.5 w-4 rounded-full bg-chart-protein" aria-hidden /> 7-day trend
            </li>
          </ul>
        </div>
        <WeightChart data={points} unit={unit} target={target} ticks={ticks} span={span} />
        {points.length < 4 && (
          <p className="mt-2 text-sm text-muted-foreground">
            A few more weigh-ins and the trend line starts to smooth out daily swings.
          </p>
        )}
        <details className="mt-4">
          <summary className="cursor-pointer text-sm font-semibold">Show as table</summary>
          <div className="mt-2 max-h-72 overflow-auto">
            <table className="w-full text-sm">
              <caption className="sr-only">Weigh-ins and 7-day trend</caption>
              <thead className="text-left text-muted-foreground">
                <tr>
                  <th scope="col" className="py-1 pr-4 font-semibold">
                    Day
                  </th>
                  <th scope="col" className="py-1 pr-4 text-right font-semibold">
                    Weighed ({unit})
                  </th>
                  <th scope="col" className="py-1 text-right font-semibold">
                    Trend ({unit})
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {[...points].reverse().map((p) => (
                  <tr key={p.x}>
                    <th scope="row" className="py-1 pr-4 text-left font-normal">
                      {p.label}
                    </th>
                    <td className="py-1 pr-4 text-right numeric">{p.weight}</td>
                    <td className="py-1 text-right numeric">{p.trend}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      </section>
    </>
  );
}

function Stat({ label, value, note }: { label: string; value: string; note: string }) {
  return (
    <div className="rounded-xl border bg-card p-4">
      <dt className="text-sm text-muted-foreground">{label}</dt>
      <dd className="numeric text-2xl">{value}</dd>
      <dd className="text-sm text-muted-foreground">{note}</dd>
    </div>
  );
}

function LogWeightForm({
  units,
  today,
  lastKg,
}: {
  units: UnitSystem;
  today: string;
  lastKg: number | null;
}) {
  const save = useSaveMeasurement();
  const [day, setDay] = useState(today);
  const [value, setValue] = useState("");
  const [error, setError] = useState<string | undefined>();
  const [formError, setFormError] = useState<string | null>(null);
  const unit = weightUnit(units);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const parsed = parseOptional(value);
    const kg = parsed === null ? Number.NaN : fromDisplayWeight(parsed, units);
    const problem = parsed === null ? "Enter your weight." : boundsError("weight_kg", kg, units);
    setError(problem ?? undefined);
    if (problem) return;
    setFormError(null);
    try {
      await save.mutateAsync({ day, body: { weight_kg: kg } });
      toast.success(
        `Logged ${formatMeasurement("weight_kg", kg, units)} for ${dayLabel(day, today).toLowerCase()}`,
      );
      setValue("");
    } catch (e) {
      setFormError(errorMessage(e));
    }
  }

  return (
    <section aria-labelledby="log-heading" className="rounded-xl border bg-card p-5">
      <h2 id="log-heading" className="mb-3 text-2xl">
        Log weight
      </h2>
      <form onSubmit={submit} noValidate className="grid gap-4">
        <div className="grid grid-cols-2 gap-3">
          <Field label={`Weight (${unit})`} htmlFor="weight" error={error}>
            <Input
              {...fieldAria("weight", error)}
              inputMode="decimal"
              autoComplete="off"
              value={value}
              onChange={(e) => {
                setValue(e.target.value);
                if (error) setError(undefined);
              }}
              placeholder={lastKg !== null ? String(toDisplayWeight(lastKg, units)) : undefined}
            />
          </Field>
          <Field label="Date" htmlFor="weigh-date">
            <Input
              id="weigh-date"
              type="date"
              value={day}
              max={today}
              onChange={(e) => setDay(e.target.value || today)}
            />
          </Field>
        </div>
        <p className="-mt-1 text-sm text-muted-foreground">
          Weigh at the same time each day, ideally after waking. A second entry on the same day replaces the
          first.
        </p>
        <FormAlert message={formError} />
        <SubmitButton pending={save.isPending} pendingLabel="Saving…">
          Save weight
        </SubmitButton>
      </form>
    </section>
  );
}

function RecentWeighIns({ units, today }: { units: UnitSystem; today: string }) {
  const measurements = useMeasurements();
  const clear = useClearMeasurement();
  const save = useSaveMeasurement();
  const recent = (measurements.data ?? [])
    .filter((m) => m.weight_kg !== null)
    .reverse()
    .slice(0, 8);
  if (!recent.length) return null;

  async function remove(entry: Schemas["MeasurementOut"]) {
    try {
      await clear.mutateAsync({ entry, field: "weight_kg" });
      toast(`Removed the weigh-in for ${dayLabel(entry.measured_on, today).toLowerCase()}`, {
        action: {
          label: "Undo",
          onClick: () => save.mutate({ day: entry.measured_on, body: { weight_kg: entry.weight_kg } }),
        },
      });
    } catch (e) {
      toast.error(errorMessage(e));
    }
  }

  return (
    <section aria-labelledby="recent-heading" className="rounded-xl border bg-card p-5">
      <h2 id="recent-heading" className="mb-2 text-2xl">
        Recent weigh-ins
      </h2>
      <ul className="divide-y">
        {recent.map((m) => (
          <li key={m.measured_on} className="flex items-center justify-between gap-3 py-1.5">
            <span>{dayLabel(m.measured_on, today)}</span>
            <span className="ml-auto numeric text-lg">
              {formatMeasurement("weight_kg", m.weight_kg!, units)}
            </span>
            <Button
              variant="ghost"
              size="icon"
              aria-label={`Remove weigh-in for ${dayLabel(m.measured_on, today)}`}
              onClick={() => remove(m)}
              disabled={clear.isPending}
            >
              <Trash2 aria-hidden />
            </Button>
          </li>
        ))}
      </ul>
    </section>
  );
}
