import type { Metadata } from "next";
import Link from "next/link";

import { Calculator } from "@/components/marketing/calculator";

export const metadata: Metadata = { title: "BMI calculator" };

export default function BmiPage() {
  return (
    <div className="mx-auto max-w-5xl px-4 py-12 md:px-8 md:py-20">
      <h1 className="text-5xl">BMI calculator</h1>
      <p className="mt-4 mb-10 max-w-2xl text-lg text-muted-foreground">
        Body mass index compares weight with height. It&apos;s a quick screening number, not a measure of
        health or body fat. Want calories too? Try the{" "}
        <Link href="/tools/tdee" className="font-semibold text-primary underline underline-offset-4">
          calorie calculator
        </Link>
        .
      </p>
      <Calculator mode="bmi" />
    </div>
  );
}
