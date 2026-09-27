"use client";

import { Ruler, Trash2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/confirm-dialog";
import { Field, fieldAria, FormAlert, SubmitButton } from "@/components/forms/field";
import { PageHeader } from "@/components/layout/page-header";
import { EmptyState, ErrorState, PageSkeleton } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { errorMessage, type Schemas } from "@/lib/api/client";
import {
  useClearMeasurement,
  useMeasurements,
  useProgressSummary,
  useSaveMeasurement,
} from "@/lib/api/progress";
import { dayLabel } from "@/lib/dates";
import {
  boundsError,
  FIELD_LABELS,
  formatMeasurement,
  fromDisplayLength,
  fromDisplayWeight,
  LENGTH_FIELDS,
  lengthUnit,
  type MeasurementField,
  parseOptional,
  toDisplayLength,
  toDisplayWeight,
  weightUnit,
} from "@/lib/progress";
import type { UnitSystem } from "@/lib/units";
import { useProgressContext } from "@/lib/use-progress-context";

const FORM_FIELDS: MeasurementField[] = ["weight_kg", "body_fat_pct", ...LENGTH_FIELDS.map((f) => f.key)];
type Values = Record<MeasurementField, string> & { notes: string };

function toDisplay(field: MeasurementField, metric: number, units: UnitSystem): number {
  if (field === "weight_kg") return toDisplayWeight(metric, units);
  if (field === "body_fat_pct") return metric;
  return toDisplayLength(metric, units);
}

function fromDisplay(field: MeasurementField, value: number, units: UnitSystem): number {
  if (field === "weight_kg") return fromDisplayWeight(value, units);
  if (field === "body_fat_pct") return value;
  return fromDisplayLength(value, units);
}

function valuesFor(entry: Schemas["MeasurementOut"] | undefined, units: UnitSystem): Values {
  const values = { notes: entry?.notes ?? "" } as Values;
  for (const f of FORM_FIELDS) {
    const v = entry?.[f];
    values[f] = v === null || v === undefined ? "" : String(toDisplay(f, v, units));
  }
  return values;
}

export default function MeasurementsPage() {
  const { units, today } = useProgressContext();
  const measurements = useMeasurements();

  if (measurements.isPending || !today) return <PageSkeleton label="Loading measurements" />;
  if (measurements.error)
    return <ErrorState message={errorMessage(measurements.error)} onRetry={() => measurements.refetch()} />;

  const entries = measurements.data;
  return (
    <>
      <PageHeader
        title="Measurements"
        description="The scale can stall while your waist shrinks. A tape measure every couple of weeks tells the rest of the story."
      />
      <div className="grid gap-6 lg:grid-cols-[22rem_1fr]">
        <MeasurementForm key={units} units={units} today={today} entries={entries} />
        <div className="grid content-start gap-6">
          <Changes units={units} />
          <History entries={entries} units={units} today={today} />
        </div>
      </div>
    </>
  );
}

function MeasurementForm({
  units,
  today,
  entries,
}: {
  units: UnitSystem;
  today: string;
  entries: Schemas["MeasurementOut"][];
}) {
  const save = useSaveMeasurement();
  const [day, setDay] = useState(today);
  const existing = entries.find((e) => e.measured_on === day);
  const [values, setValues] = useState<Values>(() => valuesFor(existing, units));
  const [errors, setErrors] = useState<Partial<Record<MeasurementField, string>>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const len = lengthUnit(units);

  function pickDay(next: string) {
    setDay(next);
    setValues(
      valuesFor(
        entries.find((e) => e.measured_on === next),
        units,
      ),
    );
    setErrors({});
    setFormError(null);
  }

  const set = (key: keyof Values) => (e: React.ChangeEvent<HTMLInputElement>) => {
    setValues((v) => ({ ...v, [key]: e.target.value }));
    if (key !== "notes" && errors[key]) setErrors((errs) => ({ ...errs, [key]: undefined }));
  };

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const original = valuesFor(existing, units);
    const body: Schemas["MeasurementIn"] = {};
    const nextErrors: typeof errors = {};
    for (const f of FORM_FIELDS) {
      if (values[f].trim() === original[f]) continue;
      const parsed = parseOptional(values[f]);
      if (parsed === null) {
        body[f] = null;
        continue;
      }
      const metric = fromDisplay(f, parsed, units);
      const problem = boundsError(f, metric, units);
      if (problem) nextErrors[f] = problem;
      else body[f] = metric;
    }
    if (values.notes.trim() !== original.notes) body.notes = values.notes.trim() || null;
    setErrors(nextErrors);
    if (Object.keys(nextErrors).length) return;
    if (Object.keys(body).length === 0) return setFormError("Enter at least one measurement.");
    setFormError(null);
    try {
      const saved = await save.mutateAsync({ day, body });
      setValues(valuesFor(saved, units));
      toast.success(`Saved measurements for ${dayLabel(day, today).toLowerCase()}`);
    } catch (e) {
      setFormError(errorMessage(e));
    }
  }

  const input = (f: MeasurementField, label: string, hint?: string) => (
    <Field key={f} label={label} htmlFor={f} error={errors[f]} hint={hint} className="content-start">
      <Input
        {...fieldAria(f, errors[f], !!hint)}
        inputMode="decimal"
        autoComplete="off"
        value={values[f]}
        onChange={set(f)}
      />
    </Field>
  );

  return (
    <section aria-labelledby="form-heading" className="self-start rounded-xl border bg-card p-5">
      <h2 id="form-heading" className="mb-1 text-2xl">
        {existing ? "Update check-in" : "New check-in"}
      </h2>
      <p className="mb-4 text-sm text-muted-foreground">
        Use a soft tape, snug but not pressing into the skin. Fill in only what you measured.
      </p>
      <form onSubmit={submit} noValidate className="grid gap-4">
        <Field label="Date" htmlFor="m-date">
          <Input
            id="m-date"
            type="date"
            value={day}
            max={today}
            onChange={(e) => pickDay(e.target.value || today)}
          />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          {input("weight_kg", `Weight (${weightUnit(units)})`)}
          {input("body_fat_pct", "Body fat (%)")}
          {LENGTH_FIELDS.map((f) => input(f.key, `${f.label} (${len})`, f.hint))}
        </div>
        <Field label="Notes (optional)" htmlFor="m-notes">
          <Input id="m-notes" value={values.notes} onChange={set("notes")} maxLength={300} />
        </Field>
        <FormAlert message={formError} />
        <SubmitButton pending={save.isPending} pendingLabel="Saving…">
          Save check-in
        </SubmitButton>
      </form>
    </section>
  );
}

function Changes({ units }: { units: UnitSystem }) {
  const summary = useProgressSummary();
  const changes = summary.data?.measurements ?? [];
  if (!changes.length) return null;
  return (
    <section aria-labelledby="changes-heading">
      <h2 id="changes-heading" className="mb-3 text-2xl">
        Latest measurements
      </h2>
      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        {changes.map((c) => {
          const field = c.field as MeasurementField;
          return (
            <div key={c.field} className="rounded-xl border bg-card p-4">
              <dt className="text-sm text-muted-foreground">{FIELD_LABELS[field]}</dt>
              <dd className="numeric text-2xl">{formatMeasurement(field, c.latest, units)}</dd>
              <dd className="text-sm text-muted-foreground">
                {c.change_30d === null
                  ? "No entry from 30+ days earlier yet"
                  : c.change_30d === 0
                    ? "No change over 30 days"
                    : `${formatMeasurement(field, c.change_30d, units, { signed: true })} over 30 days`}
              </dd>
            </div>
          );
        })}
      </dl>
    </section>
  );
}

function History({
  entries,
  units,
  today,
}: {
  entries: Schemas["MeasurementOut"][];
  units: UnitSystem;
  today: string;
}) {
  const clear = useClearMeasurement();
  const [pending, setPending] = useState<Schemas["MeasurementOut"] | null>(null);
  const withTape = entries
    .filter((e) => FORM_FIELDS.some((f) => f !== "weight_kg" && e[f] !== null))
    .reverse();
  const shown = FORM_FIELDS.filter((f) => withTape.some((e) => e[f] !== null));

  async function remove(entry: Schemas["MeasurementOut"]) {
    try {
      await clear.mutateAsync({ entry });
      toast.success("Check-in deleted");
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setPending(null);
    }
  }

  return (
    <section aria-labelledby="history-heading" className="rounded-xl border bg-card p-4 md:p-5">
      <h2 id="history-heading" className="mb-3 text-2xl">
        History
      </h2>
      {withTape.length === 0 ? (
        <EmptyState
          icon={Ruler}
          title="No measurements yet"
          description="Start with your waist: it's the single most useful number alongside weight."
        />
      ) : (
        <div className="-mx-4 overflow-x-auto px-4 md:mx-0 md:px-0">
          <table className="w-full min-w-max text-sm">
            <caption className="sr-only">Measurement history, newest first</caption>
            <thead className="text-left text-muted-foreground">
              <tr>
                <th scope="col" className="py-1 pr-4 font-semibold">
                  Day
                </th>
                {shown.map((f) => (
                  <th key={f} scope="col" className="py-1 pr-4 text-right font-semibold">
                    {FIELD_LABELS[f]}
                  </th>
                ))}
                <th scope="col" className="py-1">
                  <span className="sr-only">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {withTape.map((e) => (
                <tr key={e.measured_on}>
                  <th scope="row" className="py-1 pr-4 text-left font-normal whitespace-nowrap">
                    {dayLabel(e.measured_on, today)}
                  </th>
                  {shown.map((f) => (
                    <td key={f} className="py-1 pr-4 text-right numeric whitespace-nowrap">
                      {e[f] === null ? "–" : formatMeasurement(f, e[f]!, units)}
                    </td>
                  ))}
                  <td className="py-1 text-right">
                    <Button
                      variant="ghost"
                      size="icon"
                      aria-label={`Delete check-in for ${dayLabel(e.measured_on, today)}`}
                      onClick={() => setPending(e)}
                    >
                      <Trash2 aria-hidden />
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <ConfirmDialog
        open={pending !== null}
        onOpenChange={(open) => !open && setPending(null)}
        title="Delete this check-in?"
        description={
          pending
            ? `Everything logged on ${dayLabel(pending.measured_on, today)} goes, including weight if you logged it.`
            : ""
        }
        confirmLabel="Delete check-in"
        pending={clear.isPending}
        onConfirm={() => pending && remove(pending)}
      />
    </section>
  );
}
