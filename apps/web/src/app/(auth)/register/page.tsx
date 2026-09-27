"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useQueryClient } from "@tanstack/react-query";
import { MailCheck } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";

import { Field, fieldAria, FormAlert, PasswordInput, SubmitButton } from "@/components/forms/field";
import { Input } from "@/components/ui/input";
import { api, unwrap } from "@/lib/api/client";
import { queryKeys } from "@/lib/api/queries";
import { applyApiErrors } from "@/lib/forms";
import { PASSWORD_MIN, registerSchema, type RegisterValues } from "@/lib/validation/auth";

export default function RegisterPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [formError, setFormError] = useState<string | null>(null);
  const [sentTo, setSentTo] = useState<string | null>(null);
  const { register, handleSubmit, formState, setError } = useForm<RegisterValues>({
    resolver: zodResolver(registerSchema),
    defaultValues: { acceptTerms: false, healthDataConsent: false },
  });
  const e = formState.errors;

  async function submit(values: RegisterValues) {
    setFormError(null);
    try {
      await unwrap(
        api.POST("/api/v1/auth/register", {
          body: {
            name: values.name,
            email: values.email,
            password: values.password,
            accept_terms: true,
            health_data_consent: true,
          },
        }),
      );
    } catch (error) {
      setFormError(
        applyApiErrors(error, setError, {
          name: "name",
          email: "email",
          password: "password",
          accept_terms: "acceptTerms",
          health_data_consent: "healthDataConsent",
        }),
      );
      return;
    }
    // The API answers the same way whether or not the email was new, so try signing in: it works
    // for a fresh account, and otherwise we just ask the person to check their email.
    try {
      await unwrap(
        api.POST("/api/v1/auth/login", { body: { email: values.email, password: values.password } }),
      );
      await queryClient.invalidateQueries({ queryKey: queryKeys.me });
      router.replace("/onboarding");
    } catch {
      setSentTo(values.email);
    }
  }

  if (sentTo) {
    return (
      <div className="grid gap-4">
        <MailCheck className="size-10 text-primary" aria-hidden />
        <h1 className="text-4xl">Check your email</h1>
        <p className="text-muted-foreground">
          We sent a message to <strong className="text-foreground">{sentTo}</strong> with next steps.
        </p>
        <Link href="/login" className="font-semibold text-primary underline underline-offset-4">
          Go to log in
        </Link>
      </div>
    );
  }

  return (
    <>
      <h1 className="text-4xl">Create your account</h1>
      <p className="mt-2 mb-8 text-muted-foreground">
        Already have one?{" "}
        <Link href="/login" className="font-semibold text-primary underline-offset-4 hover:underline">
          Log in
        </Link>
      </p>
      <form onSubmit={handleSubmit(submit)} noValidate className="grid gap-5">
        <Field label="Name" htmlFor="name" error={e.name?.message}>
          <Input
            autoComplete="name"
            autoFocus
            {...fieldAria("name", e.name?.message)}
            {...register("name")}
          />
        </Field>
        <Field label="Email" htmlFor="email" error={e.email?.message}>
          <Input
            type="email"
            autoComplete="email"
            {...fieldAria("email", e.email?.message)}
            {...register("email")}
          />
        </Field>
        <Field
          label="Password"
          htmlFor="password"
          hint={`At least ${PASSWORD_MIN} characters. A short phrase is easier to remember.`}
          error={e.password?.message}
        >
          <PasswordInput
            autoComplete="new-password"
            {...fieldAria("password", e.password?.message, true)}
            {...register("password")}
          />
        </Field>

        <div className="grid gap-3">
          <Consent id="terms" error={e.acceptTerms?.message} {...register("acceptTerms")}>
            I agree to the{" "}
            <Link
              href="/terms"
              target="_blank"
              className="font-semibold text-primary underline underline-offset-4"
            >
              Terms
            </Link>{" "}
            and{" "}
            <Link
              href="/privacy"
              target="_blank"
              className="font-semibold text-primary underline underline-offset-4"
            >
              Privacy Policy
            </Link>
            .
          </Consent>
          <Consent id="health" error={e.healthDataConsent?.message} {...register("healthDataConsent")}>
            I consent to FitTrack AI storing and processing my health and fitness data (like weight, meals and
            workouts) to provide the service.
          </Consent>
        </div>

        <FormAlert message={formError} />
        <SubmitButton size="lg" pending={formState.isSubmitting} pendingLabel="Creating account…">
          Create account
        </SubmitButton>
      </form>
    </>
  );
}

function Consent({
  id,
  error,
  children,
  ...input
}: React.ComponentProps<"input"> & { id: string; error?: string }) {
  return (
    <div>
      <label htmlFor={id} className="flex gap-3 text-sm">
        <input
          id={id}
          type="checkbox"
          className="mt-0.5 size-5 shrink-0 accent-[var(--leaf)]"
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? `${id}-error` : undefined}
          {...input}
        />
        <span>{children}</span>
      </label>
      {error && (
        <p id={`${id}-error`} role="alert" className="mt-1 ml-8 text-sm font-medium text-destructive">
          {error}
        </p>
      )}
    </div>
  );
}
