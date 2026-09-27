import { CalorieRing } from "@/components/nutrition/calorie-ring";
import { MacroProgressBar } from "@/components/nutrition/macro-progress-bar";
import type { Schemas } from "@/lib/api/client";
import { cn } from "@/lib/utils";

interface NutritionSummaryProps {
  totals: Schemas["NutrientTotals"];
  targets: Schemas["Targets"] | null | undefined;
  /** The green "today" panel style used on the dashboard and diary. */
  className?: string;
  footer?: React.ReactNode;
  showMicros?: boolean;
}

const nf = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 });

export function NutritionSummary({
  totals,
  targets,
  className,
  footer,
  showMicros = false,
}: NutritionSummaryProps) {
  return (
    <section
      aria-label="Daily totals"
      className={cn(
        "grid gap-6 rounded-2xl bg-leaf p-5 text-primary-foreground md:grid-cols-[auto_1fr] md:items-center md:gap-10 md:p-8 dark:bg-leaf-soft dark:text-foreground",
        className,
      )}
    >
      <div className="flex items-center gap-5 md:block">
        {targets ? (
          <CalorieRing consumed={totals.calories} target={targets.calories} inverted />
        ) : (
          <p className="numeric text-5xl">{nf.format(totals.calories)} kcal</p>
        )}
        <dl className="grid gap-2 md:mt-4 md:grid-cols-2 md:gap-6">
          <div>
            <dt className="text-sm opacity-80">Eaten</dt>
            <dd className="numeric text-2xl">{nf.format(totals.calories)}</dd>
          </div>
          {targets && (
            <div>
              <dt className="text-sm opacity-80">Target</dt>
              <dd className="numeric text-2xl">{nf.format(targets.calories)}</dd>
            </div>
          )}
        </dl>
      </div>
      <div className="grid gap-4">
        {targets ? (
          <>
            <MacroProgressBar
              macro="protein"
              consumed={totals.protein_g}
              target={targets.protein_g}
              inverted
            />
            <MacroProgressBar macro="carbs" consumed={totals.carbs_g} target={targets.carbs_g} inverted />
            <MacroProgressBar macro="fat" consumed={totals.fat_g} target={targets.fat_g} inverted />
          </>
        ) : (
          <p className="opacity-90">
            Protein {Math.round(totals.protein_g)} g, carbs {Math.round(totals.carbs_g)} g, fat{" "}
            {Math.round(totals.fat_g)} g. Set targets to track progress against them.
          </p>
        )}
        {showMicros && (
          <dl className="grid grid-cols-3 gap-3 border-t border-white/15 pt-3 text-sm">
            <div>
              <dt className="opacity-80">Fibre</dt>
              <dd>
                <span className="numeric text-lg">{Math.round(totals.fiber_g)}</span>
                {targets ? ` / ${Math.round(targets.fiber_g)}` : ""} g
              </dd>
            </div>
            <div>
              <dt className="opacity-80">Sugar</dt>
              <dd>
                <span className="numeric text-lg">{Math.round(totals.sugar_g)}</span> g
              </dd>
            </div>
            <div>
              <dt className="opacity-80">Sodium</dt>
              <dd>
                <span className="numeric text-lg">{nf.format(totals.sodium_mg)}</span> mg
              </dd>
            </div>
          </dl>
        )}
        {footer}
      </div>
    </section>
  );
}
