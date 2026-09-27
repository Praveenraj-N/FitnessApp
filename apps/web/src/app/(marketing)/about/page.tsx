import type { Metadata } from "next";

import { ProsePage } from "@/components/marketing/prose-page";

export const metadata: Metadata = { title: "About" };

export default function AboutPage() {
  return (
    <ProsePage
      title="About FitTrack AI"
      intro="Most fitness apps are built around Western food and treat workouts as an afterthought. FitTrack is built for people who eat dosa for breakfast and train legs on Thursday."
    >
      <h2>What we believe</h2>
      <ul>
        <li>
          <strong>Logging has to be fast.</strong> If it takes more than a few seconds to log a common meal,
          people stop. Everything else in the app depends on that.
        </li>
        <li>
          <strong>Estimates should say they&apos;re estimates.</strong> Calorie targets, BMR, one-rep maxes
          and photo scans are all approximations. We label them that way and let you correct them.
        </li>
        <li>
          <strong>Your data is yours.</strong> Progress photos are private by default, and you can export or
          delete everything.
        </li>
        <li>
          <strong>We&apos;re not your doctor.</strong> FitTrack gives general fitness guidance. For medical
          conditions, injuries or pregnancy, talk to a professional.
        </li>
      </ul>
    </ProsePage>
  );
}
