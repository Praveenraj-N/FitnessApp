"use client";

import { animate, motion, useReducedMotion } from "motion/react";
import { useEffect, useRef, useState } from "react";

import { CalorieRing } from "@/components/nutrition/calorie-ring";

// Illustrative values for the demo only; the product takes nutrition from its sourced food database.
const ENTRIES = [
  { name: "Idli", portion: "3 pieces", kcal: 174, protein: 6, carbs: 36, fat: 1 },
  { name: "Sambar", portion: "1 ladle", kcal: 90, protein: 4, carbs: 13, fat: 3 },
  { name: "Coconut chutney", portion: "2 tbsp", kcal: 70, protein: 1, carbs: 3, fat: 6 },
  { name: "Filter coffee", portion: "1 cup", kcal: 95, protein: 3, carbs: 13, fat: 3 },
];
const TARGET = 2045;
const STEP_MS = 650;

function useCountUp(to: number, instant: boolean) {
  const [value, setValue] = useState(0);
  const from = useRef(0);
  useEffect(() => {
    if (instant) return;
    const controls = animate(from.current, to, {
      duration: 0.5,
      ease: "easeOut",
      onUpdate: (v) => {
        from.current = v;
        setValue(Math.round(v));
      },
    });
    return () => controls.stop();
  }, [to, instant]);
  return instant ? to : value;
}

/** Breakfast being logged, one item at a time, with the day's numbers catching up. */
export function DiaryDemo() {
  const reduceMotion = useReducedMotion() ?? false;
  const [revealed, setRevealed] = useState(0);

  useEffect(() => {
    if (reduceMotion) return;
    const timers = ENTRIES.map((_, i) => setTimeout(() => setRevealed(i + 1), 500 + i * STEP_MS));
    return () => timers.forEach(clearTimeout);
  }, [reduceMotion]);

  const shown = reduceMotion ? ENTRIES.length : revealed;

  const logged = ENTRIES.slice(0, shown);
  const sum = (key: "kcal" | "protein" | "carbs" | "fat") => logged.reduce((t, e) => t + e[key], 0);
  const kcal = useCountUp(sum("kcal"), reduceMotion);

  return (
    <figure className="rounded-2xl border bg-card p-5 shadow-[0_1px_0_var(--steel),0_24px_48px_-24px_rgb(22_32_28/0.25)] md:p-6">
      <div className="flex items-center gap-5">
        <CalorieRing consumed={kcal} target={TARGET} size={132} />
        <dl className="grid flex-1 gap-2 text-sm">
          {(
            [
              ["Protein", "protein", "bg-protein"],
              ["Carbs", "carbs", "bg-carbs"],
              ["Fat", "fat", "bg-fat"],
            ] as const
          ).map(([label, key, color]) => (
            <div key={key} className="flex items-center gap-2">
              <span className={`size-2.5 rounded-full ${color}`} aria-hidden />
              <dt className="text-muted-foreground">{label}</dt>
              <dd className="ml-auto numeric text-base">{sum(key)} g</dd>
            </div>
          ))}
        </dl>
      </div>

      <div className="mt-5 border-t pt-4">
        <p className="mb-2 flex items-baseline justify-between font-semibold">
          Breakfast
          <span className="numeric text-muted-foreground">{kcal} kcal</span>
        </p>
        <ul className="grid gap-1" aria-label="Breakfast entries">
          {ENTRIES.map((entry, i) => (
            <motion.li
              key={entry.name}
              initial={false}
              animate={i < shown ? { opacity: 1, y: 0 } : { opacity: 0, y: 6 }}
              transition={{ duration: 0.25 }}
              className="flex items-baseline justify-between rounded-md px-2 py-1.5 even:bg-muted/60"
            >
              <span>
                {entry.name} <span className="text-sm text-muted-foreground">{entry.portion}</span>
              </span>
              <span className="numeric text-muted-foreground">{entry.kcal}</span>
            </motion.li>
          ))}
        </ul>
      </div>
      <figcaption className="mt-4 text-xs text-muted-foreground">
        Sample breakfast with illustrative numbers. In the app, values come from the food database and you can
        adjust every portion.
      </figcaption>
    </figure>
  );
}
