import { cn } from "@/lib/utils";

export type Macro = "protein" | "carbs" | "fat";

const MACRO_STYLE: Record<Macro, { label: string; bar: string }> = {
  protein: { label: "Protein", bar: "bg-protein" },
  carbs: { label: "Carbs", bar: "bg-carbs" },
  fat: { label: "Fat", bar: "bg-fat" },
};

interface MacroProgressBarProps {
  macro: Macro;
  consumed: number;
  target: number;
  inverted?: boolean;
}

export function MacroProgressBar({ macro, consumed, target, inverted }: MacroProgressBarProps) {
  const { label, bar: color } = MACRO_STYLE[macro];
  // On the green "today" panel a green protein bar would vanish into the background.
  const bar = inverted && macro === "protein" ? "bg-white dark:bg-protein" : color;
  const pct = target > 0 ? Math.min((consumed / target) * 100, 100) : 0;
  const c = Math.round(consumed);
  const t = Math.round(target);
  return (
    <div className="grid gap-1.5">
      <div className="flex items-baseline justify-between gap-2">
        <span className="text-sm font-semibold">{label}</span>
        <span className={cn("text-sm", inverted ? "text-white/80" : "text-muted-foreground")}>
          <span className={cn("numeric text-base", inverted ? "text-white" : "text-foreground")}>{c}</span> /{" "}
          {t} g
        </span>
      </div>
      <div
        role="progressbar"
        aria-label={`${label}: ${c} of ${t} grams`}
        aria-valuemin={0}
        aria-valuemax={t}
        aria-valuenow={Math.min(c, t)}
        className={cn("h-2 overflow-hidden rounded-full", inverted ? "bg-white/15" : "bg-muted")}
      >
        <div
          className={cn("h-full rounded-full transition-[width] duration-700", bar)}
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}
