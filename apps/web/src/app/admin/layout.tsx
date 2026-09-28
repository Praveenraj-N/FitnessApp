"use client";

import { ShieldX } from "lucide-react";

import { AdminNav } from "@/components/admin/admin-ui";
import { AppShell } from "@/components/layout/app-shell";
import { AuthGate } from "@/components/layout/auth-gate";
import { EmptyState } from "@/components/states";

/** UX gate only; every /api/v1/admin route enforces the role on the server. */
export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return (
    <AuthGate requireOnboarding={false}>
      {(me) => (
        <AppShell user={me.user}>
          {me.user.role === "admin" || me.user.role === "super_admin" ? (
            <>
              <h1 className="mb-4 text-3xl md:text-4xl">Admin</h1>
              <AdminNav />
              {children}
            </>
          ) : (
            <EmptyState
              icon={ShieldX}
              title="You don't have access to this page"
              description="The admin area is only available to FitTrack staff."
              action={{ label: "Back to dashboard", href: "/dashboard" }}
            />
          )}
        </AppShell>
      )}
    </AuthGate>
  );
}
