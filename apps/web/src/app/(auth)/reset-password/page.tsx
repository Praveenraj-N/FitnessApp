"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { useForm } from "react-hook-form";

import { Field, fieldAria, FormAlert, PasswordInput, SubmitButton } from "@/components/forms/field";
import { buttonVariants } from "@/components/ui/button";
import { ApiError, api, unwrap } from "@/lib/api/client";
import { applyApiErrors } from "@/lib/forms";
import { PASSWORD_MIN, resetPasswordSchema, type ResetPasswordValues } from "@/lib/validation/auth";

function ResetForm() {
  const token = useSearchParams().get("token");
  const [done, setDone] = useState(false);
  const [linkInvalid, setLinkInvalid] = useState(!token);
  const [formError, setFormError] = useState<string | null>(null);
  const { register, handleSubmit, formState, setError } = useForm<ResetPasswordValues>({
    resolver: zodResolver(resetPasswordSchema),
  });
  const e = formState.errors;

  async function submit(values: ResetPasswordValues) {
    setFormError(null);
    try {
      await unwrap(
        api.POST("/api/v1/auth/reset-password", {
          body: { token: token ?? "", new_password: values.password },
        }),
      );
      setDone(true);
    } catch (error) {
      if (error instanceof ApiError && error.code === "INVALID_TOKEN") setLinkInvalid(true);
      else setFormError(applyApiErrors(error, setError, { new_password: "password", password: "password" }));
    }
  }

  if (done) {
    return (
      <div className="grid gap-4">
        <h1 className="text-4xl">Password updated</h1>
        <p className="text-muted-foreground">
          You&apos;ve been signed out everywhere. Log in with your new password.
        </p>
        <Link href="/login" className={buttonVariants({ size: "lg" })}>
          Log in
        </Link>
      </div>
    );
  }

  if (linkInvalid) {
    return (
      <div className="grid gap-4">
        <h1 className="text-4xl">This link has expired</h1>
        <p className="text-muted-foreground">
          Reset links work once and expire after 30 minutes. Request a new one to continue.
        </p>
        <Link href="/forgot-password" className={buttonVariants({ size: "lg" })}>
          Send a new link
        </Link>
      </div>
    );
  }

  return (
    <>
      <h1 className="text-4xl">Choose a new password</h1>
      <p className="mt-2 mb-8 text-muted-foreground">
        You&apos;ll be signed out of all devices after changing it.
      </p>
      <form onSubmit={handleSubmit(submit)} noValidate className="grid gap-5">
        <Field
          label="New password"
          htmlFor="password"
          hint={`At least ${PASSWORD_MIN} characters.`}
          error={e.password?.message}
        >
          <PasswordInput
            autoComplete="new-password"
            autoFocus
            {...fieldAria("password", e.password?.message, true)}
            {...register("password")}
          />
        </Field>
        <FormAlert message={formError} />
        <SubmitButton size="lg" pending={formState.isSubmitting} pendingLabel="Saving…">
          Save new password
        </SubmitButton>
      </form>
    </>
  );
}

export default function ResetPasswordPage() {
  return (
    <Suspense>
      <ResetForm />
    </Suspense>
  );
}
