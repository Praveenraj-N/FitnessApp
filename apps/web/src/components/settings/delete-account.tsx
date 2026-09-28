"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Field, FormAlert, PasswordInput, SubmitButton } from "@/components/forms/field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api, errorMessage, unwrap } from "@/lib/api/client";

/** Starts the 14-day deletion grace period. The API checks the password and signs out everywhere. */
export function DeleteAccount() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (confirmation !== "DELETE") {
      setError("Type DELETE in capitals to confirm.");
      return;
    }
    setPending(true);
    setError(null);
    try {
      await unwrap(api.DELETE("/api/v1/users/me", { body: { password, confirmation: "DELETE" } }));
      queryClient.clear();
      router.replace("/login?deleted=1");
    } catch (e) {
      setError(errorMessage(e));
      setPending(false);
    }
  }

  return (
    <section
      aria-labelledby="delete-heading"
      className="grid gap-3 rounded-xl border border-destructive/40 p-5"
    >
      <h2 id="delete-heading" className="text-2xl">
        Delete your account
      </h2>
      <ul className="grid list-disc gap-1 pl-5 text-sm">
        <li>You&apos;re signed out on every device straight away, and Premium stops renewing.</li>
        <li>
          After 14 days your profile, food diary, workouts, measurements, photos and AI conversations are
          permanently deleted. Until then, the link we email you restores everything.
        </li>
        <li>Payment records are kept for 8 years because Indian accounting law requires it.</li>
        <li>Download your data first if you want a copy.</li>
      </ul>
      {!open ? (
        <Button
          variant="outline"
          className="justify-self-start text-destructive"
          onClick={() => setOpen(true)}
        >
          Delete my account…
        </Button>
      ) : (
        <form onSubmit={submit} noValidate className="grid max-w-md gap-3" aria-label="Delete account">
          <Field label="Your password" htmlFor="delete-password">
            <PasswordInput
              id="delete-password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </Field>
          <Field label="Type DELETE to confirm" htmlFor="delete-confirm">
            <Input
              id="delete-confirm"
              autoComplete="off"
              value={confirmation}
              onChange={(e) => setConfirmation(e.target.value)}
            />
          </Field>
          <FormAlert message={error} />
          <div className="flex flex-wrap gap-2">
            <SubmitButton pending={pending} pendingLabel="Deleting…" variant="destructive">
              Delete my account
            </SubmitButton>
            <Button type="button" variant="ghost" onClick={() => setOpen(false)}>
              Keep my account
            </Button>
          </div>
        </form>
      )}
    </section>
  );
}
