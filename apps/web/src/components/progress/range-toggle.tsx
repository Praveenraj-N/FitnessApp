"use client";

import { cn } from "@/lib/utils";

interface RangeToggleProps<T extends number> {
  options: readonly { value: T; label: string }[];
  value: T;
  onChange: (value: T) => void;
  label?: string;
}

export function RangeToggle<T extends number>({
  options,
  value,
  onChange,
  label = "Time range",
}: RangeToggleProps<T>) {
  return (
    <div className="inline-flex rounded-lg border bg-surface p-1" role="group" aria-label={label}>
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          aria-pressed={value === o.value}
          onClick={() => onChange(o.value)}
          className={cn(
            "rounded-md px-3 py-1.5 text-sm",
            value === o.value ? "bg-primary font-semibold text-primary-foreground" : "text-muted-foreground",
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}
