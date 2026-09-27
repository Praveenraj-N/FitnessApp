"use client";

import { useState } from "react";
import { toast } from "sonner";

import { Field, FormAlert, SubmitButton } from "@/components/forms/field";
import { Input } from "@/components/ui/input";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { api, unwrap } from "@/lib/api/client";
import { useInvalidateNutrition } from "@/lib/api/nutrition";
import { applyApiErrors } from "@/lib/forms";
import { mealLabel, type MealType } from "@/lib/meals";

interface QuickAddSheetProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  date: string;
  meal: MealType;
}

/** For meals eaten out: log calories (and macros if known) without picking foods. */
export function QuickAddCaloriesSheet({ open, onOpenChange, date, meal }: QuickAddSheetProps) {
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="bottom" className="mx-auto w-full max-w-lg rounded-t-2xl pb-6">
        <SheetHeader>
          <SheetTitle className="font-heading text-2xl">
            Quick add to {mealLabel(meal).toLowerCase()}
          </SheetTitle>
          <SheetDescription>
            For a meal out or anything hard to break down. Macros are optional.
          </SheetDescription>
        </SheetHeader>
        {open && <QuickAddForm date={date} meal={meal} onDone={() => onOpenChange(false)} />}
      </SheetContent>
    </Sheet>
  );
}

function QuickAddForm({ date, meal, onDone }: { date: string; meal: MealType; onDone: () => void }) {
  const invalidate = useInvalidateNutrition();
  const [values, setValues] = useState({ name: "", calories: "", protein: "", carbs: "", fat: "" });
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const set = (key: keyof typeof values) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setValues((v) => ({ ...v, [key]: e.target.value }));

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const calories = Number(values.calories);
    if (!(calories > 0 && calories <= 10000)) return setError("Enter calories between 1 and 10,000.");
    setError(null);
    setPending(true);
    try {
      const num = (v: string) => (v.trim() === "" ? 0 : Number(v));
      await unwrap(
        api.POST("/api/v1/nutrition/logs/quick-add", {
          body: {
            name: values.name.trim() || "Quick add",
            calories,
            protein_g: num(values.protein),
            carbs_g: num(values.carbs),
            fat_g: num(values.fat),
            meal_type: meal,
            log_date: date,
          },
        }),
      );
      invalidate();
      toast.success(`Added ${calories} kcal to ${mealLabel(meal).toLowerCase()}`);
      onDone();
    } catch (e) {
      setError(applyApiErrors(e, () => undefined, {}));
    } finally {
      setPending(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate className="grid gap-4 px-4">
      <Field label="What was it? (optional)" htmlFor="qa-name">
        <Input id="qa-name" value={values.name} onChange={set("name")} placeholder="e.g. Wedding lunch" />
      </Field>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Field label="Calories" htmlFor="qa-kcal">
          <Input
            id="qa-kcal"
            inputMode="numeric"
            value={values.calories}
            onChange={set("calories")}
            autoFocus
          />
        </Field>
        <Field label="Protein (g)" htmlFor="qa-p">
          <Input id="qa-p" inputMode="decimal" value={values.protein} onChange={set("protein")} />
        </Field>
        <Field label="Carbs (g)" htmlFor="qa-c">
          <Input id="qa-c" inputMode="decimal" value={values.carbs} onChange={set("carbs")} />
        </Field>
        <Field label="Fat (g)" htmlFor="qa-f">
          <Input id="qa-f" inputMode="decimal" value={values.fat} onChange={set("fat")} />
        </Field>
      </div>
      <FormAlert message={error} />
      <SubmitButton size="lg" pending={pending} pendingLabel="Adding…">
        Add calories
      </SubmitButton>
    </form>
  );
}
