"use client";

import { CircleAlert, CircleCheck, CircleX, Info } from "lucide-react";

import { Stat } from "@/components/admin/admin-ui";
import { ErrorState, PageSkeleton } from "@/components/states";
import { useSystemHealth } from "@/lib/api/admin";
import { errorMessage } from "@/lib/api/client";

const ICON = {
  ok: { icon: CircleCheck, className: "text-primary", label: "OK" },
  degraded: { icon: CircleAlert, className: "text-turmeric", label: "Needs attention" },
  down: { icon: CircleX, className: "text-destructive", label: "Down" },
  info: { icon: Info, className: "text-muted-foreground", label: "Configuration" },
} as const;

const COUNTS: Record<string, string> = {
  failed_scans: "Failed meal scans",
  failed_ai_calls: "Failed AI calls",
  failed_reports: "Failed reports",
  webhook_errors: "Webhook errors",
  unprocessed_webhooks: "Stuck webhooks",
};

export default function SystemPage() {
  const health = useSystemHealth();
  if (health.isPending) return <PageSkeleton label="Checking the system" />;
  if (health.error)
    return <ErrorState message={errorMessage(health.error)} onRetry={() => health.refetch()} />;
  const h = health.data;
  const overall = ICON[h.status];

  return (
    <div className="grid gap-6">
      <p className="flex items-center gap-2 text-xl font-semibold" role="status">
        <overall.icon className={`size-6 ${overall.className}`} aria-hidden />
        {h.status === "ok"
          ? "Everything is working"
          : h.status === "degraded"
            ? "Something needs attention"
            : "Something is down"}
      </p>
      <ul className="grid gap-2">
        {h.checks.map((c) => {
          const s = ICON[c.status];
          return (
            <li key={c.name} className="flex items-center gap-3 rounded-xl border bg-card p-4">
              <s.icon className={`size-5 shrink-0 ${s.className}`} aria-label={s.label} />
              <span className="font-semibold">{c.name}</span>
              <span className="text-muted-foreground">{c.detail}</span>
              {c.latency_ms !== null && c.latency_ms !== undefined && (
                <span className="ml-auto text-sm text-muted-foreground">{c.latency_ms} ms</span>
              )}
            </li>
          );
        })}
      </ul>
      <section aria-labelledby="counts-heading" className="grid gap-3">
        <h2 id="counts-heading" className="text-2xl">
          Last 24 hours
        </h2>
        <dl className="grid grid-cols-2 gap-3 lg:grid-cols-5">
          {Object.entries(h.counts_24h).map(([key, value]) => (
            <Stat key={key} label={COUNTS[key] ?? key} value={value} />
          ))}
        </dl>
        <p className="text-sm text-muted-foreground">
          Background jobs running now: {h.jobs.running_in_process ?? 0}. This page refreshes every 30 seconds.
        </p>
      </section>
    </div>
  );
}
