"use client";

import { Plus, Upload } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { Badge, Pager, TableWrap, td, th } from "@/components/admin/admin-ui";
import { FoodForm, numberOrNull, toForm, type FoodFormValues } from "@/components/admin/food-form";
import { NativeSelect } from "@/components/forms/field";
import { ErrorState, PageSkeleton } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Sheet, SheetContent, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { importFoods, useAdminFoods, useFoodMutations } from "@/lib/api/admin";
import { errorMessage, type Schemas } from "@/lib/api/client";
import { useDebouncedValue } from "@/lib/api/nutrition";

const SOURCES: Record<string, string> = {
  usda_fndds: "USDA FNDDS",
  usda_sr: "USDA SR",
  indb: "INDB",
  admin: "Admin",
  user: "User",
};

export default function AdminFoodsPage() {
  const [q, setQ] = useState("");
  const [source, setSource] = useState<Schemas["FoodSource"] | "">("");
  const [filter, setFilter] = useState<"" | "unverified" | "inactive">("");
  const [offset, setOffset] = useState(0);
  const [adding, setAdding] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const search = useDebouncedValue(q);
  const foods = useAdminFoods({
    q: search,
    source: source || undefined,
    verified: filter === "unverified" ? false : undefined,
    active: filter === "inactive" ? false : undefined,
    offset,
  });
  const { create } = useFoodMutations();

  async function add(v: FoodFormValues) {
    setError(null);
    try {
      const food = await create.mutateAsync({
        name: v.name.trim(),
        verified: false,
        aliases: v.aliases
          .split(",")
          .map((a) => a.trim())
          .filter(Boolean),
        cuisine: v.cuisine.trim() || null,
        diet_type: v.diet_type,
        calories_per_100: Number(v.calories_per_100),
        protein_per_100: Number(v.protein_per_100),
        carbs_per_100: Number(v.carbs_per_100),
        fat_per_100: Number(v.fat_per_100),
        fiber_per_100: numberOrNull(v.fiber_per_100),
        sugar_per_100: numberOrNull(v.sugar_per_100),
        sodium_mg_per_100: numberOrNull(v.sodium_mg_per_100),
        servings: v.servings
          .filter((s) => s.label.trim())
          .map((s, i) => ({ label: s.label.trim(), grams: Number(s.grams), is_default: i === 0 })),
      });
      toast.success(`${food.name} added`);
      setAdding(false);
    } catch (e) {
      setError(errorMessage(e));
    }
  }

  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-end gap-3">
        <div className="grid min-w-60 flex-1 gap-1">
          <label htmlFor="food-q" className="text-sm font-semibold">
            Search
          </label>
          <Input
            id="food-q"
            type="search"
            placeholder="Name or alias"
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setOffset(0);
            }}
          />
        </div>
        <div className="grid gap-1">
          <label htmlFor="food-source" className="text-sm font-semibold">
            Source
          </label>
          <NativeSelect
            id="food-source"
            value={source}
            onChange={(e) => setSource(e.target.value as Schemas["FoodSource"])}
          >
            <option value="">Any</option>
            {Object.entries(SOURCES)
              .filter(([k]) => k !== "user")
              .map(([k, label]) => (
                <option key={k} value={k}>
                  {label}
                </option>
              ))}
          </NativeSelect>
        </div>
        <div className="grid gap-1">
          <label htmlFor="food-filter" className="text-sm font-semibold">
            Show
          </label>
          <NativeSelect
            id="food-filter"
            value={filter}
            onChange={(e) => setFilter(e.target.value as typeof filter)}
          >
            <option value="">All</option>
            <option value="unverified">Unverified</option>
            <option value="inactive">Hidden</option>
          </NativeSelect>
        </div>
        <Button onClick={() => setAdding(true)}>
          <Plus aria-hidden /> Add food
        </Button>
      </div>

      {foods.isPending ? (
        <PageSkeleton label="Loading foods" />
      ) : foods.error ? (
        <ErrorState message={errorMessage(foods.error)} onRetry={() => foods.refetch()} />
      ) : (
        <div>
          <TableWrap caption="Foods">
            <thead>
              <tr>
                <th className={th} scope="col">
                  Food
                </th>
                <th className={`${th} text-right`} scope="col">
                  kcal / 100 g
                </th>
                <th className={`${th} text-right`} scope="col">
                  P / C / F g
                </th>
                <th className={th} scope="col">
                  Source
                </th>
                <th className={th} scope="col">
                  State
                </th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {foods.data.items.map((f) => (
                <tr key={f.id}>
                  <td className={td}>
                    <Link
                      href={`/admin/foods/${f.id}`}
                      className="font-semibold text-primary hover:underline"
                    >
                      {f.name}
                    </Link>
                    {f.aliases.length > 0 && (
                      <span className="block max-w-72 truncate text-muted-foreground">
                        {f.aliases.join(", ")}
                      </span>
                    )}
                  </td>
                  <td className={`${td} text-right numeric`}>{Math.round(f.calories_per_100)}</td>
                  <td className={`${td} text-right`}>
                    {f.protein_per_100} / {f.carbs_per_100} / {f.fat_per_100}
                  </td>
                  <td className={td}>{SOURCES[f.source] ?? f.source}</td>
                  <td className={`${td} space-x-1`}>
                    {f.verified ? <Badge tone="good">Verified</Badge> : <Badge tone="warn">Unverified</Badge>}
                    {!f.is_active && <Badge tone="bad">Hidden</Badge>}
                  </td>
                </tr>
              ))}
            </tbody>
          </TableWrap>
          <Pager total={foods.data.total} offset={offset} limit={25} onChange={setOffset} />
        </div>
      )}

      <ImportCsv />

      <Sheet open={adding} onOpenChange={setAdding}>
        <SheetContent side="right" className="w-full overflow-y-auto sm:max-w-xl">
          <SheetHeader>
            <SheetTitle className="font-heading text-2xl">Add a food</SheetTitle>
          </SheetHeader>
          <div className="px-4 pb-6">
            {adding && (
              <FoodForm
                initial={toForm()}
                nutrientsEditable
                submitLabel="Add food"
                pending={create.isPending}
                error={error}
                onSubmit={add}
              />
            )}
          </div>
        </SheetContent>
      </Sheet>
    </div>
  );
}

function ImportCsv() {
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<Schemas["ImportResult"] | null>(null);
  const [busy, setBusy] = useState(false);

  async function run(dryRun: boolean) {
    if (!file) return;
    setBusy(true);
    try {
      const data = await importFoods(file, dryRun);
      setResult(data);
      if (!data.dry_run) toast.success(`Imported: ${data.created} added, ${data.updated} updated`);
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  const errors = result?.rows.filter((r) => r.action === "error") ?? [];
  return (
    <section aria-labelledby="import-heading" className="grid gap-3 rounded-xl border bg-card p-5">
      <h2 id="import-heading" className="text-2xl">
        Import foods from CSV
      </h2>
      <p className="max-w-prose text-sm text-muted-foreground">
        Columns:{" "}
        <code>
          ref, name, aliases, category, diet_type, calories, protein_g, carbs_g, fat_g, fiber_g, sugar_g,
          sodium_mg, serving_label, serving_grams, source
        </code>
        . Values are per 100 g; separate aliases with |. Rows with an existing ref update that food. Check the
        file first; if any row has a problem, nothing is saved.
      </p>
      <div className="flex flex-wrap items-center gap-2">
        <label htmlFor="import-file" className="sr-only">
          CSV file
        </label>
        <input
          id="import-file"
          type="file"
          accept=".csv,text/csv"
          onChange={(e) => {
            setFile(e.target.files?.[0] ?? null);
            setResult(null);
          }}
          className="text-sm"
        />
        <Button variant="outline" disabled={!file || busy} onClick={() => run(true)}>
          Check file
        </Button>
        <Button
          disabled={!file || busy || !result || !result.dry_run || errors.length > 0}
          onClick={() => run(false)}
        >
          <Upload aria-hidden /> Import
        </Button>
      </div>
      {result && (
        <div role="status" className="grid gap-2 text-sm">
          <p className="font-semibold">
            {result.dry_run ? "Check: " : "Imported: "}
            {result.created} to add, {result.updated} to update, {result.errors} with problems
          </p>
          {errors.length > 0 && (
            <ul className="grid gap-1">
              {errors.slice(0, 50).map((r) => (
                <li key={r.row}>
                  Row {r.row}
                  {r.name ? ` (${r.name})` : ""}: {r.errors.join("; ")}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </section>
  );
}
