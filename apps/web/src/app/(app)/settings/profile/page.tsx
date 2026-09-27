"use client";

import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { ProfileForm } from "@/components/profile/profile-form";
import { ErrorState, PageSkeleton } from "@/components/states";
import { api, errorMessage, unwrap } from "@/lib/api/client";
import { queryKeys, useMe } from "@/lib/api/queries";

export default function ProfileSettingsPage() {
  const me = useMe();
  const queryClient = useQueryClient();

  if (me.isPending) return <PageSkeleton label="Loading your profile" />;
  if (me.error) return <ErrorState message={errorMessage(me.error)} onRetry={() => me.refetch()} />;

  return (
    <ProfileForm
      // Remount when the saved profile changes so the form shows the stored values.
      key={me.data.profile?.onboarding_completed_at ?? "new"}
      profile={me.data.profile}
      submitLabel="Save profile"
      pendingLabel="Saving…"
      onSubmit={async (payload) => {
        await unwrap(api.PUT("/api/v1/users/me/profile", { body: payload }));
        await queryClient.invalidateQueries({ queryKey: queryKeys.me });
        toast.success("Profile saved. Your estimates are updated; review your targets if your goal changed.");
      }}
    />
  );
}
