"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { useForm } from "react-hook-form";

import { Field, fieldAria, FormAlert, PasswordInput, SubmitButton } from "@/components/forms/field";
import { Input } from "@/components/ui/input";
import { api, unwrap } from "@/lib/api/client";
import { queryKeys } from "@/lib/api/queries";
import { applyApiErrors } from "@/lib/forms";
import { safeNextPath } from "@/lib/navigation";
import { loginSchema, type LoginValues } from "@/lib/validation/auth";

function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const queryClient = useQueryClient();
  const [formError, setFormError] = useState<string | null>(null);
  const { register, handleSubmit, formState, setError } = useForm<LoginValues>({
    resolver: zodResolver(loginSchema),
  });
  const e = formState.errors;

  async function submit(values: LoginValues) {
    setFormError(null);
    try {
      await unwrap(api.POST("/api/v1/auth/login", { body: values }));
      await queryClient.invalidateQueries({ queryKey: queryKeys.me });
      router.replace(safeNextPath(params.get("next")));
    } catch (error) {
      setFormError(applyApiErrors(error, setError, { email: "email", password: "password" }));
    }
  }

  return (
    <form onSubmit={handleSubmit(submit)} noValidate className="grid gap-5">
      {params.get("deleted") === "1" && (
        <FormAlert
          tone="success"
          message="Your account will be deleted in 14 days and you've been signed out everywhere. We've emailed you a link in case you change your mind."
        />
      )}
      <Field label="Email" htmlFor="email" error={e.email?.message}>
        <Input
          type="email"
          autoComplete="email"
          autoFocus
          {...fieldAria("email", e.email?.message)}
          {...register("email")}
        />
      </Field>
      <Field label="Password" htmlFor="password" error={e.password?.message}>
        <PasswordInput
          autoComplete="current-password"
          {...fieldAria("password", e.password?.message)}
          {...register("password")}
        />
      </Field>
      <Link
        href="/forgot-password"
        className="-mt-2 justify-self-start text-sm font-semibold text-primary underline-offset-4 hover:underline"
      >
        Forgot your password?
      </Link>
      <FormAlert message={formError} />
      <SubmitButton size="lg" pending={formState.isSubmitting} pendingLabel="Logging in…">
        Log in
      </SubmitButton>
    </form>
  );
}

export default function LoginPage() {
  return (
    <>
      <h1 className="text-4xl">Log in</h1>
      <p className="mt-2 mb-8 text-muted-foreground">
        New to FitTrack?{" "}
        <Link href="/register" className="font-semibold text-primary underline-offset-4 hover:underline">
          Create an account
        </Link>
      </p>
      <Suspense>
        <LoginForm />
      </Suspense>
    </>
  );
}
