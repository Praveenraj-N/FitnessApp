"use client";

import { Plus } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Badge, Pager, TableWrap, td, th } from "@/components/admin/admin-ui";
import { Field, FormAlert, NativeSelect, SubmitButton } from "@/components/forms/field";
import { ErrorState, PageSkeleton } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Sheet, SheetContent, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { useAdminExercises, useExerciseMutations } from "@/lib/api/admin";
import { errorMessage, type Schemas } from "@/lib/api/client";
import { useDebouncedValue } from "@/lib/api/nutrition";
import { useMuscleGroups } from "@/lib/api/workouts";

export default function AdminExercisesPage() {
  const [q, setQ] = useState("");
  const [offset, setOffset] = useState(0);
  const [adding, setAdding] = useState(false);
  const search = useDebouncedValue(q);
  const exercises = useAdminExercises({ q: search, offset });
  const { update } = useExerciseMutations();

  async function toggle(e: Schemas["AdminExerciseRow"]) {
    try {
      await update.mutateAsync({ id: e.id, body: { is_active: !e.is_active } });
      toast.success(e.is_active ? `${e.name} hidden from the library` : `${e.name} is back in the library`);
    } catch (err) {
      toast.error(errorMessage(err));
    }
  }

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-end gap-3">
        <div className="grid min-w-60 flex-1 gap-1">
          <label htmlFor="ex-q" className="text-sm font-semibold">
            Search
          </label>
          <Input
            id="ex-q"
            type="search"
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setOffset(0);
            }}
          />
        </div>
        <Button onClick={() => setAdding(true)}>
          <Plus aria-hidden /> Add exercise
        </Button>
      </div>
      {exercises.isPending ? (
        <PageSkeleton label="Loading exercises" />
      ) : exercises.error ? (
        <ErrorState message={errorMessage(exercises.error)} onRetry={() => exercises.refetch()} />
      ) : (
        <div>
          <TableWrap caption="Exercise library">
            <thead>
              <tr>
                <th className={th} scope="col">
                  Exercise
                </th>
                <th className={th} scope="col">
                  Main muscle
                </th>
                <th className={th} scope="col">
                  Equipment
                </th>
                <th className={th} scope="col">
                  Level
                </th>
                <th className={th} scope="col">
                  <span className="sr-only">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {exercises.data.items.map((e) => (
                <tr key={e.id}>
                  <td className={td}>
                    <span className="font-semibold">{e.name}</span>{" "}
                    {!e.is_active && <Badge tone="bad">Hidden</Badge>}
                  </td>
                  <td className={td}>{e.primary_muscle}</td>
                  <td className={td}>{e.equipment.replace("_", " ")}</td>
                  <td className={td}>{e.difficulty}</td>
                  <td className={td}>
                    <Button variant="ghost" size="sm" onClick={() => toggle(e)}>
                      {e.is_active ? "Hide" : "Show"}
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </TableWrap>
          <Pager total={exercises.data.total} offset={offset} limit={25} onChange={setOffset} />
        </div>
      )}
      <Sheet open={adding} onOpenChange={setAdding}>
        <SheetContent side="right" className="w-full overflow-y-auto sm:max-w-lg">
          <SheetHeader>
            <SheetTitle className="font-heading text-2xl">Add an exercise</SheetTitle>
          </SheetHeader>
          <div className="px-4 pb-6">{adding && <ExerciseForm onDone={() => setAdding(false)} />}</div>
        </SheetContent>
      </Sheet>
    </div>
  );
}

function ExerciseForm({ onDone }: { onDone: () => void }) {
  const muscles = useMuscleGroups();
  const { create } = useExerciseMutations();
  const [error, setError] = useState<string | null>(null);
  const [v, setV] = useState({
    name: "",
    aliases: "",
    primary_muscle_slug: "",
    equipment: "barbell" as Schemas["Equipment"],
    difficulty: "beginner" as Schemas["Difficulty"],
    mechanic: "compound" as Schemas["Mechanic"],
    tracking_type: "weight_reps" as Schemas["TrackingType"],
    instructions: "",
    safety_notes: "",
  });
  const set =
    (key: keyof typeof v) =>
    (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) =>
      setV((old) => ({ ...old, [key]: e.target.value }));

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      const created = await create.mutateAsync({
        name: v.name.trim(),
        aliases: v.aliases
          .split(",")
          .map((a) => a.trim())
          .filter(Boolean),
        description: "",
        primary_muscle_slug: v.primary_muscle_slug,
        equipment: v.equipment,
        difficulty: v.difficulty,
        mechanic: v.mechanic,
        tracking_type: v.tracking_type,
        instructions: v.instructions
          .split("\n")
          .map((l) => l.trim())
          .filter(Boolean),
        safety_notes: v.safety_notes.trim() || null,
      });
      toast.success(`${created.name} added to the library`);
      onDone();
    } catch (e) {
      setError(errorMessage(e));
    }
  }

  const select = (key: keyof typeof v, label: string, options: string[]) => (
    <Field label={label} htmlFor={`ex-${key}`}>
      <NativeSelect id={`ex-${key}`} value={v[key]} onChange={set(key)}>
        {options.map((o) => (
          <option key={o} value={o}>
            {o.replace(/_/g, " ")}
          </option>
        ))}
      </NativeSelect>
    </Field>
  );

  return (
    <form onSubmit={submit} className="grid gap-3" noValidate>
      <Field label="Name" htmlFor="ex-name">
        <Input id="ex-name" value={v.name} onChange={set("name")} maxLength={100} required />
      </Field>
      <Field label="Other names" htmlFor="ex-aliases" hint="Comma separated">
        <Input id="ex-aliases" value={v.aliases} onChange={set("aliases")} />
      </Field>
      <Field label="Main muscle" htmlFor="ex-muscle">
        <NativeSelect
          id="ex-muscle"
          value={v.primary_muscle_slug}
          onChange={set("primary_muscle_slug")}
          required
        >
          <option value="">Choose…</option>
          {muscles.data?.map((m) => (
            <option key={m.slug} value={m.slug}>
              {m.name}
            </option>
          ))}
        </NativeSelect>
      </Field>
      <div className="grid grid-cols-2 gap-3">
        {select("equipment", "Equipment", [
          "barbell",
          "dumbbell",
          "machine",
          "cable",
          "bodyweight",
          "kettlebell",
          "band",
          "smith_machine",
          "cardio_machine",
          "other",
        ])}
        {select("difficulty", "Level", ["beginner", "intermediate", "advanced"])}
        {select("mechanic", "Type", ["compound", "isolation"])}
        {select("tracking_type", "Tracked as", ["weight_reps", "reps", "duration", "distance_duration"])}
      </div>
      <Field label="Steps" htmlFor="ex-steps" hint="One step per line">
        <textarea
          id="ex-steps"
          rows={4}
          value={v.instructions}
          onChange={set("instructions")}
          className="rounded-lg border border-input bg-surface px-3 py-2"
        />
      </Field>
      <Field label="Safety notes" htmlFor="ex-safety">
        <Input id="ex-safety" value={v.safety_notes} onChange={set("safety_notes")} />
      </Field>
      <FormAlert message={error} />
      <SubmitButton pending={create.isPending} pendingLabel="Adding…" className="justify-self-start">
        Add exercise
      </SubmitButton>
    </form>
  );
}
