"use client";

import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { use, useState } from "react";
import { toast } from "sonner";

import { Badge, dateTime, shortDate, Stat } from "@/components/admin/admin-ui";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { Field, FormAlert, NativeSelect, PasswordInput } from "@/components/forms/field";
import { ErrorState, PageSkeleton } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useAdminUser, useUpdateUser } from "@/lib/api/admin";
import { errorMessage, type Schemas } from "@/lib/api/client";
import { useMe } from "@/lib/api/queries";

export default function AdminUserPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const user = useAdminUser(id);
  const me = useMe();
  const update = useUpdateUser(id);
  const [confirmStatus, setConfirmStatus] = useState(false);
  const [reason, setReason] = useState("");
  const [role, setRole] = useState<Schemas["UserRole"] | null>(null);
  const [password, setPassword] = useState("");
  const [roleError, setRoleError] = useState<string | null>(null);

  if (user.isPending) return <PageSkeleton label="Loading account" />;
  if (user.error) return <ErrorState message={errorMessage(user.error)} onRetry={() => user.refetch()} />;
  const u = user.data;
  const self = me.data?.user.id === u.id;
  const superAdmin = me.data?.user.role === "super_admin";
  const suspending = u.status === "active";

  async function changeStatus() {
    try {
      await update.mutateAsync({ status: suspending ? "suspended" : "active", reason: reason || null });
      toast.success(suspending ? "Account suspended and signed out everywhere" : "Account reactivated");
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setConfirmStatus(false);
    }
  }

  async function changeRole(event: React.FormEvent) {
    event.preventDefault();
    if (!role || role === u.role) return;
    setRoleError(null);
    try {
      await update.mutateAsync({ role, current_password: password });
      toast.success("Role changed");
      setPassword("");
    } catch (e) {
      setRoleError(errorMessage(e));
    }
  }

  return (
    <div className="grid gap-6">
      <Link href="/admin/users" className="flex items-center gap-1 text-sm text-primary">
        <ArrowLeft className="size-4" aria-hidden /> All users
      </Link>
      <header className="grid gap-1">
        <h2 className="text-3xl">{u.email}</h2>
        <p className="flex flex-wrap items-center gap-2 text-muted-foreground">
          {u.name ?? "No name"}, joined {shortDate.format(new Date(u.created_at))}
          <Badge tone={u.status === "active" ? "good" : "bad"}>{u.status}</Badge>
          <Badge>{u.role.replace("_", " ")}</Badge>
          {u.is_premium && <Badge tone="good">Premium</Badge>}
          {!u.email_verified && <Badge tone="warn">Email unverified</Badge>}
        </p>
      </header>

      <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Food entries" value={u.food_logs} />
        <Stat label="Workouts" value={u.workouts} />
        <Stat label="Weigh-ins" value={u.weigh_ins} />
        <Stat
          label="AI use"
          value={u.scans + u.coach_messages}
          note={`${u.scans} scans, ${u.coach_messages} coach`}
        />
      </dl>

      <dl className="grid gap-2 rounded-xl border bg-card p-5 text-sm sm:grid-cols-2">
        <div>
          <dt className="text-muted-foreground">Profile</dt>
          <dd>
            {u.onboarded ? `${u.goal?.replace("_", " ")}, ${u.diet?.replace("_", "-")}` : "Not onboarded"}
          </dd>
        </div>
        <div>
          <dt className="text-muted-foreground">Subscription</dt>
          <dd>
            {u.subscription_plan
              ? `${u.subscription_plan}, ${u.subscription_status}${u.subscription_period_end ? ` until ${shortDate.format(new Date(u.subscription_period_end))}` : ""}`
              : "None"}
          </dd>
        </div>
        <div>
          <dt className="text-muted-foreground">Last login</dt>
          <dd>{u.last_login_at ? dateTime.format(new Date(u.last_login_at)) : "Never"}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">Signed-in devices</dt>
          <dd>{u.active_sessions}</dd>
        </div>
      </dl>
      <p className="text-sm text-muted-foreground">
        Admins see counts, not people&apos;s logs or photos.{" "}
        <Link
          href={`/admin/audit-logs?target=${u.id}`}
          className="font-semibold text-primary underline underline-offset-4"
        >
          Audit history for this account
        </Link>
      </p>

      {self ? (
        <p className="text-muted-foreground">This is your account; change it in Settings.</p>
      ) : (
        <div className="grid gap-6 md:grid-cols-2">
          <section
            aria-labelledby="status-heading"
            className="grid content-start gap-3 rounded-xl border bg-card p-5"
          >
            <h3 id="status-heading" className="text-xl">
              {suspending ? "Suspend account" : "Reactivate account"}
            </h3>
            <p className="text-sm text-muted-foreground">
              {suspending
                ? "Suspending signs the person out on every device and blocks logging in. Their data is kept."
                : "The person can log in again."}
            </p>
            <Field label="Reason (kept in the audit log)" htmlFor="status-reason">
              <Input
                id="status-reason"
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                maxLength={300}
              />
            </Field>
            <Button
              variant="outline"
              className={
                suspending
                  ? "justify-self-start border-destructive/50 text-destructive"
                  : "justify-self-start"
              }
              onClick={() => setConfirmStatus(true)}
            >
              {suspending ? "Suspend account" : "Reactivate account"}
            </Button>
          </section>

          {superAdmin && (
            <form
              onSubmit={changeRole}
              className="grid content-start gap-3 rounded-xl border bg-card p-5"
              aria-labelledby="role-heading"
            >
              <h3 id="role-heading" className="text-xl">
                Role
              </h3>
              <Field label="Role" htmlFor="role">
                <NativeSelect
                  id="role"
                  value={role ?? u.role}
                  onChange={(e) => setRole(e.target.value as Schemas["UserRole"])}
                >
                  <option value="user">User</option>
                  <option value="admin">Admin</option>
                </NativeSelect>
              </Field>
              <Field
                label="Your password"
                htmlFor="role-password"
                hint="Role changes need you to confirm who you are."
              >
                <PasswordInput
                  id="role-password"
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
              </Field>
              <FormAlert message={roleError} />
              <Button
                type="submit"
                className="justify-self-start"
                disabled={!role || role === u.role || !password || update.isPending}
              >
                Change role
              </Button>
            </form>
          )}
        </div>
      )}

      <ConfirmDialog
        open={confirmStatus}
        onOpenChange={setConfirmStatus}
        title={suspending ? `Suspend ${u.email}?` : `Reactivate ${u.email}?`}
        description={
          suspending
            ? "They'll be signed out everywhere and can't log in until reactivated. This is recorded in the audit log."
            : "They'll be able to log in again. This is recorded in the audit log."
        }
        confirmLabel={suspending ? "Suspend account" : "Reactivate account"}
        pending={update.isPending}
        onConfirm={changeStatus}
      />
    </div>
  );
}
