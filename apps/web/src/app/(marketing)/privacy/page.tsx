import type { Metadata } from "next";

import { ProsePage } from "@/components/marketing/prose-page";
import { siteConfig } from "@/config/site";

export const metadata: Metadata = { title: "Privacy Policy" };

export default function PrivacyPage() {
  return (
    <ProsePage
      title="Privacy Policy"
      intro={
        <>
          <p>Last updated 27 September 2026.</p>
          <p className="mt-2 text-base">
            This policy is a working draft and will be reviewed by a legal professional before public launch.
          </p>
        </>
      }
    >
      <h2>What we collect</h2>
      <ul>
        <li>Account details: name, email, optional phone number, and a securely hashed password.</li>
        <li>
          Fitness profile: date of birth, height, weight, activity level, goals, diet preference and
          allergies.
        </li>
        <li>What you log: meals, workouts, body measurements and progress photos.</li>
        <li>Food photos you choose to scan, and your conversations with FitCoach AI.</li>
        <li>Security records: sign-in times, IP address and browser type, used to protect your account.</li>
      </ul>

      <h2>Why we use it</h2>
      <p>
        To provide the service: calculating estimates and targets, showing your progress and answering your
        questions. We process health-related data only with the consent you give when you create an account,
        and you can withdraw it by deleting your account.
      </p>

      <h2>AI processing</h2>
      <p>
        When you scan a meal or chat with FitCoach AI, the photo or the relevant parts of your data are sent
        to an AI provider to produce a response. They are not used to train AI models without your separate,
        explicit permission.
      </p>

      <h2>Progress photos</h2>
      <p>
        Progress photos are private by default, stored encrypted in cloud storage, and only shown to you
        through short-lived links. You can download or delete any photo at any time.
      </p>

      <h2>Sharing</h2>
      <p>
        We don&apos;t sell your data. We share it only with service providers who run parts of FitTrack for us
        (hosting, email, payments, AI), under contracts that limit how they can use it, or when the law
        requires it.
      </p>

      <h2>Keeping and deleting data</h2>
      <p>
        You can delete your account from settings. After a 14-day grace period we permanently delete your
        profile, logs, photos and conversations. Payment records are kept for as long as tax law requires,
        with your personal details removed.
      </p>

      <h2>Your rights</h2>
      <p>
        You can access, correct, export or delete your data, and withdraw consent. Under India&apos;s Digital
        Personal Data Protection Act, 2023, you can also raise a grievance with us.
      </p>

      <h2>Contact</h2>
      <p>
        Write to <a href={`mailto:${siteConfig.contactEmail}`}>{siteConfig.contactEmail}</a>.
      </p>
    </ProsePage>
  );
}
