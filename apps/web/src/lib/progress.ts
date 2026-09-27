/** Body-measurement fields, unit conversion and plain-language trend descriptions. */

import { kgToLb, lbToKg, round1, type UnitSystem } from "@/lib/units";

const CM_PER_INCH = 2.54;

export type LengthField = "waist_cm" | "chest_cm" | "hip_cm" | "arm_cm" | "thigh_cm" | "neck_cm";
export type MeasurementField = "weight_kg" | "body_fat_pct" | LengthField;

export const LENGTH_FIELDS: { key: LengthField; label: string; hint: string }[] = [
  { key: "waist_cm", label: "Waist", hint: "At the navel, relaxed" },
  { key: "chest_cm", label: "Chest", hint: "Across the nipples" },
  { key: "hip_cm", label: "Hips", hint: "At the widest point" },
  { key: "arm_cm", label: "Arm", hint: "Upper arm, at the widest point" },
  { key: "thigh_cm", label: "Thigh", hint: "Just below the glutes" },
  { key: "neck_cm", label: "Neck", hint: "Just below the Adam's apple" },
];

export const FIELD_LABELS: Record<MeasurementField, string> = {
  weight_kg: "Weight",
  body_fat_pct: "Body fat",
  ...Object.fromEntries(LENGTH_FIELDS.map((f) => [f.key, f.label])),
} as Record<MeasurementField, string>;

export function weightUnit(system: UnitSystem): "kg" | "lb" {
  return system === "metric" ? "kg" : "lb";
}

export function lengthUnit(system: UnitSystem): "cm" | "in" {
  return system === "metric" ? "cm" : "in";
}

/** kg → the user's unit, for display and form defaults. */
export function toDisplayWeight(kg: number, system: UnitSystem): number {
  return system === "metric" ? round1(kg) : round1(kgToLb(kg));
}

export function fromDisplayWeight(value: number, system: UnitSystem): number {
  return system === "metric" ? value : lbToKg(value);
}

export function toDisplayLength(cm: number, system: UnitSystem): number {
  return system === "metric" ? round1(cm) : round1(cm / CM_PER_INCH);
}

export function fromDisplayLength(value: number, system: UnitSystem): number {
  return system === "metric" ? value : value * CM_PER_INCH;
}

/** A value in the user's unit with its label, e.g. "71.2 kg", "+0.5 in". */
export function formatMeasurement(
  field: MeasurementField,
  value: number,
  system: UnitSystem,
  { signed = false } = {},
): string {
  let shown: number;
  let unit: string;
  if (field === "weight_kg") {
    shown = toDisplayWeight(value, system);
    unit = ` ${weightUnit(system)}`;
  } else if (field === "body_fat_pct") {
    shown = round1(value);
    unit = "%";
  } else {
    shown = toDisplayLength(value, system);
    unit = ` ${lengthUnit(system)}`;
  }
  const sign = signed && shown > 0 ? "+" : signed && shown < 0 ? "−" : "";
  return `${sign}${Math.abs(shown).toLocaleString("en-IN", { maximumFractionDigits: 1 })}${unit}`;
}

/**
 * Describes the weekly rate without judging it. Warns (gently) only when the loss is faster than
 * about 1% of body weight a week, which general guidance treats as the upper end of sustainable.
 */
export function describeRate(
  weeklyKg: number | null,
  currentKg: number | null,
  system: UnitSystem,
): { text: string; short: string; fast: boolean } | null {
  if (weeklyKg === null) return null;
  if (Math.abs(weeklyKg) < 0.05) return { text: "Holding steady", short: "Steady", fast: false };
  const amount = formatMeasurement("weight_kg", Math.abs(weeklyKg), system);
  const fast = currentKg !== null && weeklyKg < 0 && Math.abs(weeklyKg) > currentKg * 0.01;
  return {
    text: `${weeklyKg < 0 ? "Down" : "Up"} ${amount} a week`,
    short: formatMeasurement("weight_kg", weeklyKg, system, { signed: true }),
    fast,
  };
}

/** Parses a form value: "" → null, otherwise a finite positive number or NaN. */
export function parseOptional(value: string): number | null {
  const trimmed = value.trim().replace(",", ".");
  if (trimmed === "") return null;
  const n = Number(trimmed);
  return Number.isFinite(n) && n > 0 ? n : Number.NaN;
}

export const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;
export const ACCEPTED_IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp", "image/heic", "image/heif"];

/** A quick client-side check; the server re-validates the actual file content. */
export function checkPhotoFile(file: File): string | null {
  if (file.size === 0) return "That file is empty.";
  if (file.size > MAX_UPLOAD_BYTES) return "Photos can be up to 10 MB. Choose a smaller photo.";
  const typeOk = ACCEPTED_IMAGE_TYPES.includes(file.type) || /\.(jpe?g|png|webp|heic|heif)$/i.test(file.name);
  if (!typeOk) return "Choose a JPEG, PNG, WebP or HEIC photo.";
  return null;
}

/** Server-side limits (metric), mirrored here for friendly form errors. */
export const MEASUREMENT_BOUNDS: Record<MeasurementField, [number, number]> = {
  weight_kg: [20, 500],
  body_fat_pct: [1, 75],
  waist_cm: [30, 300],
  chest_cm: [30, 300],
  hip_cm: [30, 300],
  arm_cm: [10, 100],
  thigh_cm: [20, 150],
  neck_cm: [15, 80],
};

/** Checks a metric value against the limits; the message is in the user's unit. */
export function boundsError(field: MeasurementField, metricValue: number, system: UnitSystem): string | null {
  const [min, max] = MEASUREMENT_BOUNDS[field];
  if (Number.isNaN(metricValue)) return "Enter a number.";
  // The server stores 0.1 precision, so compare after the same rounding.
  const stored = round1(metricValue);
  if (stored >= min && stored <= max) return null;
  const lo = formatMeasurement(field, min, system);
  const hi = formatMeasurement(field, max, system);
  return `Enter a value between ${lo} and ${hi}.`;
}
