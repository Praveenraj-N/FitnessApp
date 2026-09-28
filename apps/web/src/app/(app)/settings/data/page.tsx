"use client";

import { Download, Lock } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { FormAlert } from "@/components/forms/field";
import { DeleteAccount } from "@/components/settings/delete-account";
import { Button } from "@/components/ui/button";
import { errorMessage } from "@/lib/api/client";
import { downloadExport } from "@/lib/api/progress";

const CONTENTS = [
  "Your profile and every calorie and macro target you've set",
  "Every food diary entry, with the nutrition values as logged",
  "Every workout set, and your personal records",
  "Weight and body measurements",
  "A list of your progress photos (download the photos themselves from the Photos page)",
];

export default function DataSettingsPage() {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function exportData() {
    setPending(true);
    setError(null);
    try {
      await downloadExport();
      toast.success("Export downloaded");
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="grid gap-8">
      <section aria-labelledby="export-heading" className="grid gap-3">
        <h2 id="export-heading" className="text-2xl">
          Download your data
        </h2>
        <p className="text-muted-foreground">
          A ZIP of spreadsheet (CSV) files you can open in Excel, Google Sheets or Numbers. It includes:
        </p>
        <ul className="grid list-disc gap-1 pl-5">
          {CONTENTS.map((c) => (
            <li key={c}>{c}</li>
          ))}
        </ul>
        <FormAlert message={error} />
        <Button onClick={exportData} disabled={pending} aria-busy={pending} className="justify-self-start">
          <Download aria-hidden /> {pending ? "Preparing export…" : "Download my data"}
        </Button>
      </section>

      <section aria-labelledby="privacy-heading" className="grid gap-2 rounded-xl border bg-card p-5">
        <h2 id="privacy-heading" className="flex items-center gap-2 text-2xl">
          <Lock className="size-5 text-primary" aria-hidden /> How your data is kept
        </h2>
        <ul className="grid list-disc gap-1 pl-5 text-sm">
          <li>Your logs, measurements and photos are visible only to you.</li>
          <li>Progress photos are stored privately. Location and camera details are removed on upload.</li>
          <li>
            We don&apos;t sell your data. The{" "}
            <Link href="/privacy" className="font-semibold text-primary underline underline-offset-4">
              privacy policy
            </Link>{" "}
            lists the service providers that help run FitTrack.
          </li>
        </ul>
      </section>

      <DeleteAccount />
    </div>
  );
}
