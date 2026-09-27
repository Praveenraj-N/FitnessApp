"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { Field, fieldAria, FormAlert, NativeSelect, SubmitButton } from "@/components/forms/field";
import { Input } from "@/components/ui/input";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { api, type Schemas, unwrap } from "@/lib/api/client";
import { useInvalidateNutrition } from "@/lib/api/nutrition";
import { applyApiErrors } from "@/lib/forms";

const optional = z.preprocess(
  (v) => (v === "" || v === undefined ? undefined : v),
  z.coerce.number().min(0).optional(),
);

export const customFoodSchema = z.object({
  name: z.string().trim().min(1, "Enter a name.").max(150),
  servingLabel: z.string().trim().min(1, "Describe the serving, e.g. 1 bowl.").max(120),
  servingGrams: z.coerce
    .number({ error: "Enter the serving weight." })
    .positive("Enter the serving weight.")
    .max(2000),
  calories: z.coerce.number({ error: "Enter calories." }).min(0).max(5000),
  protein: z.coerce.number().min(0).max(500),
  carbs: z.coerce.number().min(0).max(1000),
  fat: z.coerce.number().min(0).max(500),
  fiber: optional,
  dietType: z.enum(["vegan", "veg", "egg", "non_veg"]),
});
type Input_ = z.input<typeof customFoodSchema>;
type Values = z.output<typeof customFoodSchema>;

const API_FIELDS = {
  name: "name",
  serving_label: "servingLabel",
  serving_grams: "servingGrams",
  calories: "calories",
  protein_g: "protein",
  carbs_g: "carbs",
  fat_g: "fat",
  fiber_g: "fiber",
} as const;

interface CustomFoodSheetProps {
  initialName: string | null;
  onOpenChange: (open: boolean) => void;
  onCreated: (food: Schemas["FoodOut"]) => void;
}

export function CustomFoodSheet({ initialName, onOpenChange, onCreated }: CustomFoodSheetProps) {
  return (
    <Sheet open={initialName !== null} onOpenChange={onOpenChange}>
      <SheetContent
        side="bottom"
        className="mx-auto max-h-[92dvh] w-full max-w-lg overflow-y-auto rounded-t-2xl pb-6"
      >
        <SheetHeader>
          <SheetTitle className="font-heading text-2xl">Add a custom food</SheetTitle>
          <SheetDescription>
            Use the values from a nutrition label or your recipe, for one serving. Only you can see it.
          </SheetDescription>
        </SheetHeader>
        {initialName !== null && (
          <CustomFoodForm key={initialName} initialName={initialName} onCreated={onCreated} />
        )}
      </SheetContent>
    </Sheet>
  );
}

function CustomFoodForm({
  initialName,
  onCreated,
}: {
  initialName: string;
  onCreated: (food: Schemas["FoodOut"]) => void;
}) {
  const invalidate = useInvalidateNutrition();
  const [formError, setFormError] = useState<string | null>(null);
  const { register, handleSubmit, formState, setError } = useForm<Input_, unknown, Values>({
    resolver: zodResolver(customFoodSchema),
    defaultValues: {
      name: initialName,
      servingLabel: "1 serving",
      servingGrams: "",
      calories: "",
      protein: "0",
      carbs: "0",
      fat: "0",
      fiber: "",
      dietType: "veg",
    },
  });
  const e = formState.errors;

  async function submit(v: Values) {
    setFormError(null);
    try {
      const food = await unwrap(
        api.POST("/api/v1/nutrition/foods", {
          body: {
            name: v.name,
            serving_label: v.servingLabel,
            serving_grams: v.servingGrams,
            calories: v.calories,
            protein_g: v.protein,
            carbs_g: v.carbs,
            fat_g: v.fat,
            fiber_g: v.fiber ?? null,
            diet_type: v.dietType,
          },
        }),
      );
      invalidate();
      onCreated(food);
    } catch (error) {
      setFormError(applyApiErrors(error, setError, API_FIELDS));
    }
  }

  const num = (id: string, label: string, name: keyof Input_, error?: string) => (
    <Field label={label} htmlFor={id} error={error}>
      <Input inputMode="decimal" {...fieldAria(id, error)} {...register(name)} />
    </Field>
  );

  return (
    <form onSubmit={handleSubmit(submit)} noValidate className="grid gap-4 px-4">
      <Field label="Name" htmlFor="cf-name" error={e.name?.message}>
        <Input {...fieldAria("cf-name", e.name?.message)} {...register("name")} />
      </Field>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Serving" htmlFor="cf-serving" error={e.servingLabel?.message}>
          <Input {...fieldAria("cf-serving", e.servingLabel?.message)} {...register("servingLabel")} />
        </Field>
        {num("cf-grams", "Serving weight (g)", "servingGrams", e.servingGrams?.message)}
      </div>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {num("cf-kcal", "Calories", "calories", e.calories?.message)}
        {num("cf-protein", "Protein (g)", "protein", e.protein?.message)}
        {num("cf-carbs", "Carbs (g)", "carbs", e.carbs?.message)}
        {num("cf-fat", "Fat (g)", "fat", e.fat?.message)}
      </div>
      <div className="grid grid-cols-2 gap-3">
        {num("cf-fiber", "Fibre (g, optional)", "fiber", e.fiber?.message)}
        <Field label="Diet" htmlFor="cf-diet">
          <NativeSelect id="cf-diet" {...register("dietType")}>
            <option value="vegan">Vegan</option>
            <option value="veg">Vegetarian</option>
            <option value="egg">Contains egg</option>
            <option value="non_veg">Non-vegetarian</option>
          </NativeSelect>
        </Field>
      </div>
      <FormAlert message={formError} />
      <SubmitButton size="lg" pending={formState.isSubmitting} pendingLabel="Saving…">
        Save food
      </SubmitButton>
    </form>
  );
}
