"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";

import { ErrorState, PageSkeleton } from "@/components/states";
import { ApiError, errorMessage, SESSION_EXPIRED_EVENT, type Schemas } from "@/lib/api/client";
import { useMe } from "@/lib/api/queries";

interface AuthGateProps {
  /** Send users who haven't finished onboarding to /onboarding. */
  requireOnboarding?: boolean;
  children: (me: Schemas["MeOut"]) => ReactNode;
}

/**
 * Loads the signed-in user and handles the signed-out and not-onboarded cases.
 * This is UX; the API authorizes every request itself.
 */
export function AuthGate({ requireOnboarding = true, children }: AuthGateProps) {
  const router = useRouter();
  const pathname = usePathname();
  const me = useMe();
  const unauthenticated = me.error instanceof ApiError && me.error.status === 401;

  useEffect(() => {
    const toLogin = () => router.replace(`/login?next=${encodeURIComponent(pathname)}`);
    window.addEventListener(SESSION_EXPIRED_EVENT, toLogin);
    return () => window.removeEventListener(SESSION_EXPIRED_EVENT, toLogin);
  }, [router, pathname]);

  const needsOnboarding = requireOnboarding && me.data && !me.data.onboarding_complete;

  useEffect(() => {
    if (unauthenticated) router.replace(`/login?next=${encodeURIComponent(pathname)}`);
    else if (needsOnboarding) router.replace("/onboarding");
  }, [unauthenticated, needsOnboarding, router, pathname]);

  if (me.data && !needsOnboarding) return <>{children(me.data)}</>;
  if (me.error && !unauthenticated) {
    return (
      <div className="mx-auto max-w-lg p-6">
        <ErrorState message={errorMessage(me.error)} onRetry={() => me.refetch()} />
      </div>
    );
  }
  return (
    <div className="mx-auto w-full max-w-5xl p-6">
      <PageSkeleton label="Loading your account" />
    </div>
  );
}
