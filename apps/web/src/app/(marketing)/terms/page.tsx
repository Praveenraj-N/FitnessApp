import type { Metadata } from "next";

import { ProsePage } from "@/components/marketing/prose-page";
import { siteConfig } from "@/config/site";

export const metadata: Metadata = { title: "Terms of Service" };

export default function TermsPage() {
  return (
    <ProsePage
      title="Terms of Service"
      intro={
        <>
          <p>Last updated 27 September 2026.</p>
          <p className="mt-2 text-base">
            These terms are a working draft and will be reviewed by a legal professional before public launch.
          </p>
        </>
      }
    >
      <h2>Who can use FitTrack</h2>
      <p>You must be at least 18 years old and give accurate information when you sign up.</p>

      <h2>Not medical advice</h2>
      <p>
        FitTrack AI provides general fitness and nutrition tracking. Calorie targets, body metrics, food-scan
        results, strength estimates and AI Coach answers are estimates, not medical advice, diagnosis or
        treatment. Consult a qualified professional before changing your diet or exercise, especially if you
        have a medical condition, an injury, or are pregnant.
      </p>

      <h2>Your account</h2>
      <p>
        Keep your password private. You&apos;re responsible for activity on your account. Tell us straight
        away if you think someone else has access.
      </p>

      <h2>Your content</h2>
      <p>
        You own what you log and upload. You give us permission to store and process it only to run the
        service for you.
      </p>

      <h2>Premium</h2>
      <p>
        Premium is billed in advance for the period you choose and renews automatically until you cancel.
        Cancelling stops the next renewal; you keep Premium until the end of the paid period.
      </p>

      <h2>Acceptable use</h2>
      <p>
        Don&apos;t misuse the service: no attempts to access other people&apos;s data, disrupt the service, or
        upload content you don&apos;t have the right to share.
      </p>

      <h2>Contact</h2>
      <p>
        Questions about these terms:{" "}
        <a href={`mailto:${siteConfig.contactEmail}`}>{siteConfig.contactEmail}</a>.
      </p>
    </ProsePage>
  );
}
