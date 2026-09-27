import { cn } from "@/lib/utils";

interface CalorieRingProps {
  consumed: number;
  target: number;
  size?: number;
  className?: string;
  /** Colours for use on the dark "today" panel. */
  inverted?: boolean;
}

const nf = new Intl.NumberFormat("en-IN");

/**
 * Calories left today as the headline number; the ring fills with what's been eaten.
 * Over target, the ring turns chili and the headline switches to "over".
 */
export function CalorieRing({ consumed, target, size = 176, className, inverted }: CalorieRingProps) {
  const stroke = 12;
  const radius = (size - stroke) / 2;
  const circumference = 2 * Math.PI * radius;
  const ratio = target > 0 ? Math.min(consumed / target, 1) : 0;
  const over = consumed > target && target > 0;
  const remaining = Math.abs(Math.round(target - consumed));

  return (
    <div
      role="img"
      aria-label={
        over
          ? `${nf.format(remaining)} kcal over your ${nf.format(target)} kcal target`
          : `${nf.format(remaining)} kcal left of ${nf.format(target)} kcal target, ${nf.format(consumed)} eaten`
      }
      className={cn("relative inline-grid place-items-center", className)}
      style={{ width: size, height: size }}
    >
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} className="-rotate-90" aria-hidden>
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          strokeWidth={stroke}
          className={inverted ? "stroke-white/15" : "stroke-muted"}
        />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          strokeWidth={stroke}
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={circumference * (1 - ratio)}
          className={cn(
            "transition-[stroke-dashoffset] duration-700",
            over ? "stroke-chili" : "stroke-turmeric",
          )}
        />
      </svg>
      <div className="absolute grid place-items-center text-center" aria-hidden>
        <span className="numeric text-5xl leading-none">{nf.format(remaining)}</span>
        <span className={cn("mt-1 text-sm", inverted ? "text-white/75" : "text-muted-foreground")}>
          {over ? "kcal over" : "kcal left"}
        </span>
      </div>
    </div>
  );
}
