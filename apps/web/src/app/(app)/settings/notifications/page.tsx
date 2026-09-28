"use client";

import { useState } from "react";
import { toast } from "sonner";

import { FormAlert, SubmitButton } from "@/components/forms/field";
import { ErrorState, PageSkeleton } from "@/components/states";
import { Input } from "@/components/ui/input";
import { errorMessage, type Schemas } from "@/lib/api/client";
import { type Preference, usePreferences, useSavePreferences } from "@/lib/api/notifications";

const COPY: Record<Preference["type"], { label: string; hint: string }> = {
  meal_reminder: {
    label: "Meal reminder",
    hint: "If nothing is in your food diary by this time.",
  },
  workout_reminder: {
    label: "Workout reminder",
    hint: "On the days your active plan has a workout, if you haven't started it.",
  },
  weigh_in_reminder: {
    label: "Weekly weigh-in",
    hint: "On Sundays, if you haven't logged your weight in the past week.",
  },
  pr: { label: "Personal records", hint: "When a workout beats one of your bests." },
  achievement: { label: "Achievements", hint: "When you unlock a badge." },
  subscription: { label: "Premium", hint: "When Premium starts, or a renewal payment fails." },
};

type Row = Schemas["PreferenceIn"] & { is_reminder: boolean };

function toRows(prefs: Preference[]): Row[] {
  return prefs.map((p) => ({
    type: p.type,
    in_app: p.in_app,
    email: p.email,
    local_time: p.local_time?.slice(0, 5) ?? null,
    is_reminder: p.is_reminder,
  }));
}

export default function NotificationSettingsPage() {
  const prefs = usePreferences();
  if (prefs.isPending) return <PageSkeleton label="Loading notification settings" />;
  if (prefs.error) return <ErrorState message={errorMessage(prefs.error)} onRetry={() => prefs.refetch()} />;
  return <PreferencesForm initial={toRows(prefs.data)} />;
}

function PreferencesForm({ initial }: { initial: Row[] }) {
  const save = useSavePreferences();
  const [rows, setRows] = useState(initial);
  const [error, setError] = useState<string | null>(null);

  const update = (type: Row["type"], patch: Partial<Row>) =>
    setRows((old) => old.map((r) => (r.type === type ? { ...r, ...patch } : r)));

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      const saved = await save.mutateAsync(
        rows.map(({ type, in_app, email, local_time }) => ({ type, in_app, email, local_time })),
      );
      setRows(toRows(saved));
      toast.success("Notification settings saved");
    } catch (e) {
      setError(errorMessage(e));
    }
  }

  const reminders = rows.filter((r) => r.is_reminder);
  const events = rows.filter((r) => !r.is_reminder);

  return (
    <form onSubmit={submit} noValidate className="grid gap-8" aria-label="Notification settings">
      <fieldset className="grid gap-4">
        <legend className="mb-1 text-2xl">Reminders</legend>
        <p className="text-sm text-muted-foreground">
          Sent once a day at most, at the time you choose in your profile&apos;s timezone, and only when
          there&apos;s still something to do. Email reminders need a verified email address.
        </p>
        {reminders.map((r) => (
          <div key={r.type} className="grid gap-3 rounded-xl border bg-card p-4">
            <div>
              <p className="font-semibold">{COPY[r.type].label}</p>
              <p className="text-sm text-muted-foreground">{COPY[r.type].hint}</p>
            </div>
            <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
              <Toggle label="In the app" checked={r.in_app} onChange={(v) => update(r.type, { in_app: v })} />
              <Toggle
                label="By email"
                checked={r.email ?? false}
                onChange={(v) => update(r.type, { email: v })}
              />
              <label className="flex items-center gap-2 text-sm">
                At
                <Input
                  type="time"
                  aria-label={`${COPY[r.type].label} time`}
                  className="w-32"
                  value={r.local_time ?? ""}
                  onChange={(e) => update(r.type, { local_time: e.target.value || null })}
                  disabled={!r.in_app && !r.email}
                />
              </label>
            </div>
          </div>
        ))}
      </fieldset>

      <fieldset className="grid gap-3">
        <legend className="mb-1 text-2xl">In the app</legend>
        {events.map((r) => (
          <div key={r.type} className="flex items-center justify-between gap-4 rounded-xl border bg-card p-4">
            <div>
              <p className="font-semibold">{COPY[r.type].label}</p>
              <p className="text-sm text-muted-foreground">{COPY[r.type].hint}</p>
            </div>
            <Toggle
              label={`Show ${COPY[r.type].label.toLowerCase()}`}
              hideLabel
              checked={r.in_app}
              onChange={(v) => update(r.type, { in_app: v })}
            />
          </div>
        ))}
      </fieldset>

      <FormAlert message={error} />
      <SubmitButton pending={save.isPending} pendingLabel="Saving…" className="justify-self-start">
        Save notification settings
      </SubmitButton>
    </form>
  );
}

function Toggle({
  label,
  checked,
  onChange,
  hideLabel,
}: {
  label: string;
  checked: boolean;
  onChange: (value: boolean) => void;
  hideLabel?: boolean;
}) {
  return (
    <label className="flex items-center gap-2 text-sm">
      <input
        type="checkbox"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        className="size-4 accent-[var(--leaf)]"
      />
      <span className={hideLabel ? "sr-only" : undefined}>{label}</span>
    </label>
  );
}
