"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { Logo } from "@/components/brand/logo";
import { AuthGate } from "@/components/layout/auth-gate";
import { ProfileForm } from "@/components/profile/profile-form";
import { TargetsReview } from "@/components/profile/targets-review";
import { api, unwrap } from "@/lib/api/client";
import { queryKeys } from "@/lib/api/queries";

const STEPS = ["About you and your routine", "Your daily targets"] as const;

export default function OnboardingPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [stage, setStage] = useState<0 | 1>(0);

  return (
    <AuthGate requireOnboarding={false}>
      {(me) => (
        <div className="mx-auto w-full max-w-2xl px-4 py-8 md:py-12">
          <Logo href="/onboarding" />
          <p className="mt-8 text-sm font-semibold text-muted-foreground" aria-live="polite">
            Step {stage + 1} of {STEPS.length}: {STEPS[stage]}
          </p>
          <div className="mt-2 mb-8 flex gap-1.5" aria-hidden>
            {STEPS.map((s, i) => (
              <span
                key={s}
                className={`h-1.5 flex-1 rounded-full ${i <= stage ? "bg-primary" : "bg-muted"}`}
              />
            ))}
          </div>

          {stage === 0 ? (
            <>
              <h1 className="mb-2 text-4xl">
                {me.user.name ? `Welcome, ${me.user.name.split(" ")[0]}` : "Welcome"}
              </h1>
              <p className="mb-8 max-w-prose text-muted-foreground">
                A few details let FitTrack estimate how much energy you use and suggest daily targets. You can
                change any of this later.
              </p>
              <ProfileForm
                profile={me.profile}
                stepped
                submitLabel="See my targets"
                pendingLabel="Saving…"
                onSubmit={async (payload) => {
                  await unwrap(api.PUT("/api/v1/users/me/profile", { body: payload }));
                  await queryClient.invalidateQueries({ queryKey: queryKeys.me });
                  setStage(1);
                  window.scrollTo({ top: 0 });
                }}
              />
            </>
          ) : (
            <>
              <h1 className="mb-2 text-4xl">Your daily targets</h1>
              <p className="mb-8 max-w-prose text-muted-foreground">
                These are starting points based on your profile. Your weight trend over the next few weeks is
                the best guide for adjusting them.
              </p>
              <TargetsReview
                saveLabel="Use these targets"
                onSaved={(result) => {
                  result.warnings.forEach((w) => toast.warning(w));
                  toast.success("Targets saved. You're all set.");
                  router.replace("/dashboard");
                }}
              />
              <button
                type="button"
                onClick={() => setStage(0)}
                className="mt-6 text-sm font-semibold text-primary underline underline-offset-4"
              >
                Edit my details
              </button>
            </>
          )}
        </div>
      )}
    </AuthGate>
  );
}
