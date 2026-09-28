"use client";

import { Crown } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

import { buttonVariants } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { type Entitlement, useEntitlement } from "@/lib/api/premium";
import { cn } from "@/lib/utils";

interface UpsellProps {
  title: string;
  description: string;
  className?: string;
}

/** Says what Premium adds here and links to the plans. Never blocks free features. */
export function PremiumUpsell({ title, description, className }: UpsellProps) {
  return (
    <section
      className={cn("grid gap-3 rounded-2xl border border-turmeric/60 bg-turmeric-soft/50 p-5", className)}
    >
      <p className="flex items-center gap-2 text-sm font-semibold">
        <Crown className="size-4 text-turmeric" aria-hidden /> Premium
      </p>
      <h2 className="text-2xl">{title}</h2>
      <p className="max-w-prose text-muted-foreground">{description}</p>
      <Link href="/premium" className={cn(buttonVariants(), "justify-self-start")}>
        See Premium plans
      </Link>
    </section>
  );
}

/**
 * Shows children when the person has the feature, otherwise the upsell. This only decides what
 * to show: the API refuses premium requests from free accounts either way.
 */
export function PremiumGate({
  feature,
  children,
  ...upsell
}: UpsellProps & { feature: Entitlement; children: ReactNode }) {
  const { allowed, loading } = useEntitlement(feature);
  if (loading) return <Skeleton className="h-40 rounded-2xl" />;
  return allowed ? <>{children}</> : <PremiumUpsell {...upsell} />;
}
