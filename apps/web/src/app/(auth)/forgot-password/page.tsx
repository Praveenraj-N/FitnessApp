"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useState } from "react";
import { useForm } from "react-hook-form";

import { Field, fieldAria, FormAlert, SubmitButton } from "@/components/forms/field";
import { Input } from "@/components/ui/input";
import { api, unwrap } from "@/lib/api/client";
import { applyApiErrors } from "@/lib/forms";
import { forgotPasswordSchema, type ForgotPasswordValues } from "@/lib/validation/auth";

export default function ForgotPasswordPage() {
  const [sentTo, setSentTo] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const { register, handleSubmit, formState, setError } = useForm<ForgotPasswordValues>({
    resolver: zodResolver(forgotPasswordSchema),
  });
  const e = formState.errors;

  async function submit(values: ForgotPasswordValues) {
    setFormError(null);
    try {
      await unwrap(api.POST("/api/v1/auth/forgot-password", { body: values }));
      setSentTo(values.email);
    } catch (error) {
      setFormError(applyApiErrors(error, setError, { email: "email" }));
    }
  }

  if (sentTo) {
    return (
      <div className="grid gap-4">
        <h1 className="text-4xl">Check your email</h1>
        <p className="text-muted-foreground">
          If <strong className="text-foreground">{sentTo}</strong> has a FitTrack account, a reset link is on
          its way. It works once and expires in 30 minutes.
        </p>
        <p className="text-sm text-muted-foreground">
          Nothing arrived? Check spam, or{" "}
          <button
            type="button"
            onClick={() => setSentTo(null)}
            className="font-semibold text-primary underline underline-offset-4"
          >
            try a different email
          </button>
          .
        </p>
      </div>
    );
  }

  return (
    <>
      <h1 className="text-4xl">Reset your password</h1>
      <p className="mt-2 mb-8 text-muted-foreground">
        Enter your account email and we&apos;ll send you a reset link.
      </p>
      <form onSubmit={handleSubmit(submit)} noValidate className="grid gap-5">
        <Field label="Email" htmlFor="email" error={e.email?.message}>
          <Input
            type="email"
            autoComplete="email"
            autoFocus
            {...fieldAria("email", e.email?.message)}
            {...register("email")}
          />
        </Field>
        <FormAlert message={formError} />
        <SubmitButton size="lg" pending={formState.isSubmitting} pendingLabel="Sending…">
          Send reset link
        </SubmitButton>
        <Link
          href="/login"
          className="justify-self-start text-sm font-semibold text-primary underline-offset-4 hover:underline"
        >
          Back to log in
        </Link>
      </form>
    </>
  );
}
