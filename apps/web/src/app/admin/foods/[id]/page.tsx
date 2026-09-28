"use client";

import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { use, useState } from "react";
import { toast } from "sonner";

import { Badge } from "@/components/admin/admin-ui";
import { FoodForm, numberOrNull, toForm, type FoodFormValues } from "@/components/admin/food-form";
import { ErrorState, PageSkeleton } from "@/components/states";
import { Button } from "@/components/ui/button";
import { useAdminFood, useFoodMutations } from "@/lib/api/admin";
import { errorMessage, type Schemas } from "@/lib/api/client";

export default function AdminFoodPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const food = useAdminFood(id);
  const { update, verify } = useFoodMutations();
  const [error, setError] = useState<string | null>(null);

  if (food.isPending) return <PageSkeleton label="Loading food" />;
  if (food.error) return <ErrorState message={errorMessage(food.error)} onRetry={() => food.refetch()} />;
  const f = food.data;

  async function save(v: FoodFormValues) {
    setError(null);
    const body: Schemas["AdminFoodUpdate"] = {
      name: v.name.trim(),
      aliases: v.aliases
        .split(",")
        .map((a) => a.trim())
        .filter(Boolean),
      cuisine: v.cuisine.trim() || null,
      diet_type: v.diet_type,
      servings: v.servings
        .filter((s) => s.label.trim())
        .map((s, i) => ({ label: s.label.trim(), grams: Number(s.grams), is_default: i === 0 })),
    };
    if (f.nutrients_editable) {
      Object.assign(body, {
        calories_per_100: Number(v.calories_per_100),
        protein_per_100: Number(v.protein_per_100),
        carbs_per_100: Number(v.carbs_per_100),
        fat_per_100: Number(v.fat_per_100),
        fiber_per_100: numberOrNull(v.fiber_per_100),
        sugar_per_100: numberOrNull(v.sugar_per_100),
        sodium_mg_per_100: numberOrNull(v.sodium_mg_per_100),
      });
    }
    try {
      await update.mutateAsync({ id, body });
      toast.success("Food saved");
    } catch (e) {
      setError(errorMessage(e));
    }
  }

  async function toggle(action: "verify" | "active") {
    try {
      if (action === "verify") await verify.mutateAsync({ id, verified: !f.verified });
      else await update.mutateAsync({ id, body: { is_active: !f.is_active } });
    } catch (e) {
      toast.error(errorMessage(e));
    }
  }

  return (
    <div className="grid max-w-3xl gap-6">
      <Link href="/admin/foods" className="flex items-center gap-1 text-sm text-primary">
        <ArrowLeft className="size-4" aria-hidden /> All foods
      </Link>
      <header className="grid gap-2">
        <h2 className="text-3xl">{f.name}</h2>
        <p className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
          Source: {f.source.replace("_", " ").toUpperCase()}
          {f.source_ref ? ` ${f.source_ref}` : ""}
          {f.verified ? <Badge tone="good">Verified</Badge> : <Badge tone="warn">Unverified</Badge>}
          {!f.is_active && <Badge tone="bad">Hidden from search</Badge>}
        </p>
        {f.source_description && <p className="text-sm text-muted-foreground">{f.source_description}</p>}
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" size="sm" onClick={() => toggle("verify")}>
            {f.verified ? "Mark unverified" : "Mark verified"}
          </Button>
          <Button variant="outline" size="sm" onClick={() => toggle("active")}>
            {f.is_active ? "Hide from search" : "Show in search"}
          </Button>
        </div>
        <p className="text-sm text-muted-foreground">
          Foods are never deleted, because diary entries point to them; hiding removes them from search.
        </p>
      </header>
      <FoodForm
        key={f.id + f.name}
        initial={toForm(f)}
        nutrientsEditable={f.nutrients_editable}
        submitLabel="Save changes"
        pending={update.isPending}
        error={error}
        onSubmit={save}
      />
    </div>
  );
}
