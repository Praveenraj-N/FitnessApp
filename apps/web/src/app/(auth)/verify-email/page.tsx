"use client";

import { useQueryClient } from "@tanstack/react-query";
import { CircleCheck, CircleX, Loader2 } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";

import { buttonVariants } from "@/components/ui/button";
import { api, errorMessage, unwrap } from "@/lib/api/client";
import { queryKeys } from "@/lib/api/queries";

type Status = "verifying" | "verified" | "failed";

function Verify() {
  const token = useSearchParams().get("token");
  const queryClient = useQueryClient();
  const [status, setStatus] = useState<Status>(token ? "verifying" : "failed");
  const [message, setMessage] = useState("This link is missing its code.");
  const started = useRef(false);

  useEffect(() => {
    // Tokens are single-use; guard against React running the effect twice in development.
    if (!token || started.current) return;
    started.current = true;
    unwrap(api.POST("/api/v1/auth/verify-email", { body: { token } }))
      .then(() => {
        setStatus("verified");
        queryClient.invalidateQueries({ queryKey: queryKeys.me });
      })
      .catch((error) => {
        setMessage(errorMessage(error));
        setStatus("failed");
      });
  }, [token, queryClient]);

  if (status === "verifying") {
    return (
      <div className="grid gap-4" aria-live="polite">
        <Loader2 className="size-10 animate-spin text-primary" aria-hidden />
        <h1 className="text-4xl">Verifying your email…</h1>
      </div>
    );
  }
  if (status === "verified") {
    return (
      <div className="grid gap-4" aria-live="polite">
        <CircleCheck className="size-10 text-primary" aria-hidden />
        <h1 className="text-4xl">Email verified</h1>
        <p className="text-muted-foreground">Thanks. Every feature is now available to your account.</p>
        <Link href="/dashboard" className={buttonVariants({ size: "lg" })}>
          Go to dashboard
        </Link>
      </div>
    );
  }
  return (
    <div className="grid gap-4" aria-live="polite">
      <CircleX className="size-10 text-destructive" aria-hidden />
      <h1 className="text-4xl">We couldn&apos;t verify this link</h1>
      <p className="text-muted-foreground">
        {message} Log in and use &ldquo;Resend email&rdquo; on your dashboard to get a new link.
      </p>
      <Link href="/login" className={buttonVariants({ size: "lg", variant: "outline" })}>
        Log in
      </Link>
    </div>
  );
}

export default function VerifyEmailPage() {
  return (
    <Suspense>
      <Verify />
    </Suspense>
  );
}
