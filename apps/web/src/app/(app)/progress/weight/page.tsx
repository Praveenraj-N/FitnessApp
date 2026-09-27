import { Scale } from "lucide-react";

import { UpcomingFeature } from "@/components/layout/upcoming-feature";

export const metadata = { title: "Weight" };

export default function Page() {
  return (
    <UpcomingFeature
      title="Weight"
      description="Your weight trend over time."
      icon={Scale}
      whatYouCanDo={["Log weigh-ins", "See a smoothed 7-day trend, not daily noise"]}
      fallback={{ label: "Back to dashboard", href: "/dashboard" }}
    />
  );
}
