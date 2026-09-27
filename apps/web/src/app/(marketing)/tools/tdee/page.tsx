import type { Metadata } from "next";
import Link from "next/link";

import { Calculator } from "@/components/marketing/calculator";

export const metadata: Metadata = { title: "Calorie calculator (BMR and TDEE)" };

export default function TdeePage() {
  return (
    <div className="mx-auto max-w-5xl px-4 py-12 md:px-8 md:py-20">
      <h1 className="text-5xl">How many calories do you need?</h1>
      <p className="mt-4 mb-10 max-w-2xl text-lg text-muted-foreground">
        Estimates your resting burn (BMR, using the Mifflin-St Jeor formula) and your daily burn with activity
        (TDEE), then suggests a starting target for your goal. Just need BMI? Use the{" "}
        <Link href="/tools/bmi" className="font-semibold text-primary underline underline-offset-4">
          BMI calculator
        </Link>
        .
      </p>
      <Calculator mode="tdee" />
    </div>
  );
}
