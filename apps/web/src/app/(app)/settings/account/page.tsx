"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Laptop, Smartphone } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";

import { Field, fieldAria, FormAlert, PasswordInput, SubmitButton } from "@/components/forms/field";
import { ErrorState, PageSkeleton } from "@/components/states";
import { Button } from "@/components/ui/button";
import { api, errorMessage, unwrap } from "@/lib/api/client";
import { queryKeys, useMe, useSessions } from "@/lib/api/queries";
import { applyApiErrors } from "@/lib/forms";
import { changePasswordSchema, type ChangePasswordValues } from "@/lib/validation/auth";

const when = new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "short" });

function deviceName(userAgent: string | null): string {
  if (!userAgent) return "Unknown device";
  const browser = /Edg\//.test(userAgent)
    ? "Edge"
    : /Chrome\//.test(userAgent)
      ? "Chrome"
      : /Firefox\//.test(userAgent)
        ? "Firefox"
        : /Safari\//.test(userAgent)
          ? "Safari"
          : "Browser";
  const os = /Android/.test(userAgent)
    ? "Android"
    : /iPhone|iPad/.test(userAgent)
      ? "iOS"
      : /Windows/.test(userAgent)
        ? "Windows"
        : /Mac OS/.test(userAgent)
          ? "macOS"
          : /Linux/.test(userAgent)
            ? "Linux"
            : "";
  return os ? `${browser} on ${os}` : browser;
}

export default function AccountSettingsPage() {
  const me = useMe();
  if (me.isPending) return <PageSkeleton label="Loading your account" />;
  if (me.error) return <ErrorState message={errorMessage(me.error)} onRetry={() => me.refetch()} />;

  return (
    <div className="grid gap-10">
      <section aria-labelledby="email-heading" className="grid gap-2">
        <h2 id="email-heading" className="text-2xl">
          Email
        </h2>
        <p>
          {me.data.user.email}{" "}
          <span className={me.data.user.email_verified ? "text-primary" : "text-destructive"}>
            ({me.data.user.email_verified ? "verified" : "not verified"})
          </span>
        </p>
      </section>
      <ChangePassword />
      <Devices />
    </div>
  );
}

function ChangePassword() {
  const [formError, setFormError] = useState<string | null>(null);
  const { register, handleSubmit, formState, setError, reset } = useForm<ChangePasswordValues>({
    resolver: zodResolver(changePasswordSchema),
  });
  const e = formState.errors;
  const queryClient = useQueryClient();

  async function submit(values: ChangePasswordValues) {
    setFormError(null);
    try {
      await unwrap(
        api.POST("/api/v1/auth/change-password", {
          body: { current_password: values.currentPassword, new_password: values.newPassword },
        }),
      );
      reset();
      toast.success("Password changed. Other devices have been signed out.");
      queryClient.invalidateQueries({ queryKey: queryKeys.sessions });
    } catch (error) {
      setFormError(
        applyApiErrors(error, setError, {
          current_password: "currentPassword",
          new_password: "newPassword",
          password: "newPassword",
        }),
      );
    }
  }

  return (
    <section aria-labelledby="password-heading" className="grid gap-4">
      <h2 id="password-heading" className="text-2xl">
        Change password
      </h2>
      <form onSubmit={handleSubmit(submit)} noValidate className="grid gap-4">
        <Field label="Current password" htmlFor="current-password" error={e.currentPassword?.message}>
          <PasswordInput
            autoComplete="current-password"
            {...fieldAria("current-password", e.currentPassword?.message)}
            {...register("currentPassword")}
          />
        </Field>
        <Field
          label="New password"
          htmlFor="new-password"
          hint="At least 10 characters."
          error={e.newPassword?.message}
        >
          <PasswordInput
            autoComplete="new-password"
            {...fieldAria("new-password", e.newPassword?.message, true)}
            {...register("newPassword")}
          />
        </Field>
        <FormAlert message={formError} />
        <SubmitButton
          className="justify-self-start"
          pending={formState.isSubmitting}
          pendingLabel="Changing…"
        >
          Change password
        </SubmitButton>
      </form>
    </section>
  );
}

function Devices() {
  const sessions = useSessions();
  const router = useRouter();
  const queryClient = useQueryClient();
  const revoke = useMutation({
    mutationFn: (id: string) =>
      unwrap(api.DELETE("/api/v1/users/me/sessions/{session_id}", { params: { path: { session_id: id } } })),
    onSuccess: () => {
      toast.success("Signed out of that device.");
      queryClient.invalidateQueries({ queryKey: queryKeys.sessions });
    },
    onError: (error) => toast.error(errorMessage(error)),
  });
  const logoutAll = useMutation({
    mutationFn: () => unwrap(api.POST("/api/v1/auth/logout-all")),
    onSuccess: () => {
      queryClient.clear();
      router.replace("/login");
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  return (
    <section aria-labelledby="devices-heading" className="grid gap-4">
      <h2 id="devices-heading" className="text-2xl">
        Signed-in devices
      </h2>
      {sessions.isPending ? (
        <PageSkeleton label="Loading devices" />
      ) : sessions.error ? (
        <ErrorState message={errorMessage(sessions.error)} onRetry={() => sessions.refetch()} />
      ) : (
        <ul className="divide-y rounded-xl border bg-card">
          {sessions.data.map((s) => {
            const mobile = /Android|iPhone|iPad/.test(s.user_agent ?? "");
            const Icon = mobile ? Smartphone : Laptop;
            return (
              <li key={s.id} className="flex items-center gap-3 px-4 py-3">
                <Icon className="size-5 shrink-0 text-muted-foreground" aria-hidden />
                <div className="grid min-w-0 flex-1">
                  <span className="font-semibold">
                    {deviceName(s.user_agent)}
                    {s.current && <span className="ml-2 text-sm font-normal text-primary">This device</span>}
                  </span>
                  <span className="text-sm text-muted-foreground">
                    Last active {when.format(new Date(s.last_active_at))}
                  </span>
                </div>
                {!s.current && (
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => revoke.mutate(s.id)}
                    disabled={revoke.isPending}
                  >
                    Sign out
                  </Button>
                )}
              </li>
            );
          })}
        </ul>
      )}
      <Button
        variant="destructive"
        className="justify-self-start"
        onClick={() => logoutAll.mutate()}
        disabled={logoutAll.isPending}
      >
        Sign out everywhere
      </Button>
    </section>
  );
}
