import { Bot, Camera, ChartLine, Dumbbell } from "lucide-react";
import Link from "next/link";

import { DiaryDemo } from "@/components/marketing/diary-demo";
import { buttonVariants } from "@/components/ui/button";
import { formatInr, getPlans } from "@/config/plans";
import { cn } from "@/lib/utils";

const LEG_PRESS = [
  { weight: 50, reps: 15 },
  { weight: 50, reps: 15 },
  { weight: 55, reps: 10 },
];
const legPressVolume = LEG_PRESS.reduce((t, s) => t + s.weight * s.reps, 0);

const faqs = [
  {
    q: "Does it know Indian food?",
    a: "Yes. The food database is built around what people in India actually eat, from idli and pongal to biryani and chicken 65, with household portions like pieces, ladles and cups.",
  },
  {
    q: "How accurate is the food scanner?",
    a: "It gives estimates, not measurements. A photo can't show how much oil or ghee went in, so you review every detected food and portion before anything is saved.",
  },
  {
    q: "Is my data private?",
    a: "Your logs and progress photos are private to your account. You can export your data or delete your account at any time.",
  },
  {
    q: "Is this medical advice?",
    a: "No. FitTrack is for general fitness tracking. Talk to a doctor or registered dietitian about medical conditions, pregnancy or big changes to your diet.",
  },
  {
    q: "What does Free include?",
    a: "Food logging, workout logging, personal records, body tracking and the BMI, BMR and TDEE calculators. Premium adds photo scanning, the AI coach and deeper analytics.",
  },
];

export default async function LandingPage() {
  const plans = (await getPlans()) ?? [];
  return (
    <>
      <section className="mx-auto grid max-w-6xl items-center gap-10 px-4 pt-10 pb-16 md:grid-cols-[1.1fr_1fr] md:gap-16 md:px-8 md:pt-20 md:pb-24">
        <div className="grid gap-6">
          <h1 className="text-5xl leading-[0.95] md:text-7xl">
            Your fitness. Your nutrition. One intelligent platform.
          </h1>
          <p className="max-w-xl text-lg text-muted-foreground md:text-xl">
            Track what you eat. Train smarter. Understand your progress.
          </p>
          <div className="flex flex-wrap gap-3">
            <Link href="/register" className={buttonVariants({ size: "lg" })}>
              Get started
            </Link>
            <Link href="/pricing" className={buttonVariants({ size: "lg", variant: "outline" })}>
              Explore Premium
            </Link>
          </div>
        </div>
        <DiaryDemo />
      </section>

      <section aria-labelledby="features-heading" className="border-y bg-surface">
        <div className="mx-auto grid max-w-6xl gap-14 px-4 py-16 md:px-8 md:py-24">
          <h2 id="features-heading" className="max-w-2xl text-4xl md:text-5xl">
            Built around the two things you do every day: eat and train.
          </h2>

          <Feature
            icon={Camera}
            title="Scan a plate, then check it"
            body="Take a photo of your thali and FitTrack suggests what's on it and roughly how much. You adjust portions and add the ghee it couldn't see, then save."
          >
            <ul className="grid gap-2 text-sm">
              {[
                ["Rice", "about 180 g"],
                ["Dal", "about 1 bowl"],
                ["Chicken curry", "about 120 g"],
              ].map(([food, portion]) => (
                <li key={food} className="flex justify-between rounded-lg border bg-background px-3 py-2">
                  <span className="font-semibold">{food}</span>
                  <span className="text-muted-foreground">Estimated {portion}</span>
                </li>
              ))}
              <li className="px-1 pt-1 text-xs text-muted-foreground">
                Nutrition values are estimates. Review the detected foods and serving sizes before saving.
              </li>
            </ul>
          </Feature>

          <Feature
            icon={Dumbbell}
            title="Every set, remembered"
            body="Log weight and reps as you train. FitTrack shows what you lifted last time, adds up your training volume and flags new personal records."
          >
            <div className="rounded-xl border bg-background p-4">
              <p className="mb-2 font-semibold">Leg press</p>
              <ol className="grid gap-1 text-sm">
                {LEG_PRESS.map((set, i) => (
                  <li key={i} className="flex justify-between">
                    <span className="text-muted-foreground">Set {i + 1}</span>
                    <span className="numeric text-base">
                      {set.weight} kg × {set.reps}
                    </span>
                  </li>
                ))}
              </ol>
              <p className="mt-3 flex justify-between border-t pt-2 text-sm">
                <span>Total volume</span>
                <span className="numeric text-base">{legPressVolume.toLocaleString("en-IN")} kg</span>
              </p>
            </div>
          </Feature>

          <Feature
            icon={Bot}
            title="A coach that reads your log"
            body="Ask FitCoach AI what to train today or how your squat is going. It answers from your own workouts and meals, and says so when it doesn't have the data."
          >
            <div className="grid gap-2 text-sm">
              <p className="justify-self-end rounded-2xl rounded-br-sm bg-primary px-3.5 py-2 text-primary-foreground">
                What did I do last leg day?
              </p>
              <p className="justify-self-start rounded-2xl rounded-bl-sm border bg-background px-3.5 py-2">
                You haven&apos;t logged a leg day yet. Once you do, I&apos;ll compare each session with the
                last.
              </p>
            </div>
          </Feature>

          <Feature
            icon={ChartLine}
            title="Progress you can read"
            body="Weight trends smoothed over a week, protein consistency, training frequency and strength curves, so you can see what's working."
          >
            <svg
              viewBox="0 0 240 80"
              className="w-full"
              role="img"
              aria-label="Example trend line sloping gently downward"
            >
              <polyline
                fill="none"
                stroke="var(--leaf)"
                strokeWidth="3"
                strokeLinecap="round"
                strokeLinejoin="round"
                points="4,22 34,26 64,24 94,34 124,38 154,44 184,50 214,54 236,58"
              />
              <line x1="4" y1="76" x2="236" y2="76" stroke="var(--steel)" strokeWidth="1" />
            </svg>
          </Feature>
        </div>
      </section>

      <section aria-labelledby="plans-heading" className="mx-auto max-w-6xl px-4 py-16 md:px-8 md:py-24">
        <h2 id="plans-heading" className="mb-8 text-4xl md:text-5xl">
          Start free. Upgrade when it helps.
        </h2>
        <div className="grid gap-4 md:grid-cols-2">
          {plans.map((plan) => (
            <div
              key={plan.code}
              className={cn(
                "grid content-start gap-3 rounded-2xl p-6",
                plan.code === "premium"
                  ? "bg-leaf text-primary-foreground dark:bg-leaf-soft dark:text-foreground"
                  : "border bg-card",
              )}
            >
              <h3 className="text-2xl">{plan.name}</h3>
              <p className="numeric text-4xl">
                {plan.monthlyPriceInr === null
                  ? "Premium"
                  : plan.monthlyPriceInr === 0
                    ? "₹0"
                    : `${formatInr(plan.monthlyPriceInr)}/month`}
              </p>
              <p className={plan.code === "premium" ? "opacity-85" : "text-muted-foreground"}>
                {plan.summary}
              </p>
            </div>
          ))}
        </div>
        <Link
          href="/pricing"
          className="mt-6 inline-block font-semibold text-primary underline underline-offset-4"
        >
          Compare plans
        </Link>
      </section>

      <section aria-labelledby="faq-heading" className="border-t bg-surface">
        <div className="mx-auto max-w-3xl px-4 py-16 md:px-8 md:py-24">
          <h2 id="faq-heading" className="mb-6 text-4xl">
            Questions
          </h2>
          <div className="divide-y border-y">
            {faqs.map((f) => (
              <details key={f.q} className="group py-4">
                <summary className="flex cursor-pointer list-none items-center justify-between gap-4 text-lg font-semibold">
                  {f.q}
                  <span
                    className="text-2xl leading-none text-muted-foreground transition-transform group-open:rotate-45"
                    aria-hidden
                  >
                    +
                  </span>
                </summary>
                <p className="mt-2 max-w-prose text-muted-foreground">{f.a}</p>
              </details>
            ))}
          </div>
        </div>
      </section>
    </>
  );
}

function Feature({
  icon: Icon,
  title,
  body,
  children,
}: {
  icon: typeof Camera;
  title: string;
  body: string;
  children: React.ReactNode;
}) {
  return (
    <div className="grid items-center gap-6 md:grid-cols-2 md:gap-16">
      <div className="grid gap-3">
        <Icon className="size-7 text-primary" aria-hidden />
        <h3 className="text-3xl">{title}</h3>
        <p className="max-w-prose text-muted-foreground">{body}</p>
      </div>
      <div className="max-w-md md:w-full md:justify-self-end">{children}</div>
    </div>
  );
}
