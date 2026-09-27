import type { LucideIcon } from "lucide-react";

import { EmptyState } from "@/components/states";

import { PageHeader } from "./page-header";

interface UpcomingFeatureProps {
  title: string;
  description: string;
  icon: LucideIcon;
  /** What the screen will let people do, in their words. */
  whatYouCanDo: string[];
  fallback?: { label: string; href: string };
}

/** A navigable, honest placeholder for screens that aren't built yet. */
export function UpcomingFeature({ title, description, icon, whatYouCanDo, fallback }: UpcomingFeatureProps) {
  return (
    <>
      <PageHeader title={title} description={description} />
      <section className="rounded-xl border bg-card p-5 md:p-6">
        <EmptyState
          icon={icon}
          title="This part of FitTrack isn't ready yet"
          description="It's being built next. Here's what it will do:"
          action={fallback}
        />
        <ul className="mt-4 grid list-disc gap-1.5 pl-5 text-sm">
          {whatYouCanDo.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      </section>
    </>
  );
}
