"use client";

import { useMutation } from "@tanstack/react-query";
import { MailWarning } from "lucide-react";
import { toast } from "sonner";

import { api, errorMessage, unwrap } from "@/lib/api/client";

export function VerifyEmailBanner() {
  const resend = useMutation({
    mutationFn: () => unwrap(api.POST("/api/v1/auth/resend-verification")),
    onSuccess: () => toast.success("Verification email sent. Check your inbox."),
    onError: (error) => toast.error(errorMessage(error)),
  });

  return (
    <div className="border-b bg-turmeric-soft px-4 py-2.5 text-sm md:px-8">
      <div className="mx-auto flex max-w-5xl flex-wrap items-center gap-x-3 gap-y-1">
        <MailWarning className="size-4 shrink-0" aria-hidden />
        <p>Verify your email to unlock food scanning, the AI coach and payments.</p>
        <button
          type="button"
          onClick={() => resend.mutate()}
          disabled={resend.isPending || resend.isSuccess}
          className="font-semibold underline underline-offset-4 disabled:no-underline disabled:opacity-70"
        >
          {resend.isSuccess ? "Email sent" : resend.isPending ? "Sending…" : "Resend email"}
        </button>
      </div>
    </div>
  );
}
