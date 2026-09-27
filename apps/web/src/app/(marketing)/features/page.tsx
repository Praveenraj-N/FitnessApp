import type { Metadata } from "next";
import Link from "next/link";

import { buttonVariants } from "@/components/ui/button";

export const metadata: Metadata = { title: "Features" };

const areas = [
  {
    title: "Food logging",
    items: [
      "Search a food database built around Indian dishes, with household portions like pieces, ladles and cups",
      "Log breakfast, lunch, dinner and snacks, or name your own meals",
      "Recent, favourite and frequent foods for one-tap logging",
      "Save a meal you eat often and log it in one go, or repeat yesterday's breakfast",
      "Calories, protein, carbs, fat, fiber, sugar and sodium against your targets",
    ],
  },
  {
    title: "Food scanning (Premium)",
    items: [
      "Photograph your plate to get a list of likely foods and estimated portions",
      "Edit, remove or add items before anything is saved",
      "Clear reminders that photo estimates can't see oil, ghee or hidden ingredients",
    ],
  },
  {
    title: "Training",
    items: [
      "Build a 3 to 6-day split from templates like push/pull/legs or upper/lower",
      "Log weight and reps set by set, with your previous numbers alongside",
      "A rest timer that tells you when to go again",
      "Training volume and estimated one-rep max, clearly labelled as estimates",
      "Automatic personal records, and suggested progressions you're free to ignore",
    ],
  },
  {
    title: "Progress",
    items: [
      "Weight with a smoothed weekly trend",
      "Waist, chest, arm and thigh measurements, plus optional body fat",
      "Private progress photos, front, side and back",
      "Charts for nutrition, training and body changes",
    ],
  },
  {
    title: "FitCoach AI (Premium)",
    items: [
      "Ask about your own data: what to train today, how a lift is progressing, how your protein has been",
      "Answers come from your logged data, not guesses",
      "General fitness guidance only; it won't diagnose or prescribe",
    ],
  },
];

export default function FeaturesPage() {
  return (
    <div className="mx-auto max-w-4xl px-4 py-12 md:px-8 md:py-20">
      <h1 className="text-5xl md:text-6xl">What FitTrack does</h1>
      <p className="mt-4 max-w-2xl text-lg text-muted-foreground">
        Logging comes first: it has to be quick enough to do every day. Everything else is built on top of
        what you log.
      </p>
      <div className="mt-12 grid gap-10">
        {areas.map((area) => (
          <section key={area.title} className="grid gap-3 border-t pt-6 md:grid-cols-[14rem_1fr] md:gap-10">
            <h2 className="text-3xl">{area.title}</h2>
            <ul className="grid gap-2">
              {area.items.map((item) => (
                <li key={item} className="flex gap-3">
                  <span className="mt-2.5 size-1.5 shrink-0 rounded-full bg-primary" aria-hidden />
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
      <Link href="/register" className={`${buttonVariants({ size: "lg" })} mt-12`}>
        Create a free account
      </Link>
    </div>
  );
}
