"use client";

import { AppShell } from "@/components/layout/app-shell";
import { AuthGate } from "@/components/layout/auth-gate";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return <AuthGate>{(me) => <AppShell user={me.user}>{children}</AppShell>}</AuthGate>;
}
