import { Dumbbell } from "lucide-react";

import { UpcomingFeature } from "@/components/layout/upcoming-feature";

export const metadata = { title: "Today's workout" };

export default function Page() {
  return (
    <UpcomingFeature
      title="Today's workout"
      description="What's on your plan for today."
      icon={Dumbbell}
      whatYouCanDo={[
        "See today's exercises from your plan",
        "Log weight and reps set by set, with a rest timer",
        "Compare against last time as you train",
      ]}
      fallback={{ label: "Back to dashboard", href: "/dashboard" }}
    />
  );
}
