"use client";

import { CircleCheck, RotateCcw } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";

import { FormAlert } from "@/components/forms/field";
import { Button, buttonVariants } from "@/components/ui/button";
import { api, errorMessage, unwrap } from "@/lib/api/client";

function Restore() {
  const token = useSearchParams().get("token");
  const [done, setDone] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(token ? null : "This link is missing its code.");

  // A button, not an automatic request: email link scanners open links too, and must not be
  // able to cancel a deletion on their own.
  async function restore() {
    if (!token) return;
    setPending(true);
    setError(null);
    try {
      await unwrap(api.POST("/api/v1/auth/restore-account", { body: { token } }));
      setDone(true);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setPending(false);
    }
  }

  if (done) {
    return (
      <div className="grid gap-4" aria-live="polite">
        <CircleCheck className="size-10 text-primary" aria-hidden />
        <h1 className="text-4xl">Your account is back</h1>
        <p className="text-muted-foreground">
          Nothing was deleted. Log in to carry on. Premium, if you had it, lasts until the end of the period
          you paid for and no longer renews; you can subscribe again at any time.
        </p>
        <Link href="/login" className={buttonVariants({ size: "lg" })}>
          Log in
        </Link>
      </div>
    );
  }
  return (
    <div className="grid gap-4">
      <RotateCcw className="size-10 text-primary" aria-hidden />
      <h1 className="text-4xl">Restore your account</h1>
      <p className="text-muted-foreground">
        Your account is scheduled for deletion. Restore it to keep your diary, workouts and progress.
      </p>
      <FormAlert message={error} />
      <Button size="lg" onClick={restore} disabled={!token || pending} aria-busy={pending}>
        {pending ? "Restoring…" : "Restore my account"}
      </Button>
    </div>
  );
}

export default function RestoreAccountPage() {
  return (
    <Suspense>
      <Restore />
    </Suspense>
  );
}
