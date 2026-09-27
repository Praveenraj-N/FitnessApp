import { History } from "lucide-react";

import { UpcomingFeature } from "@/components/layout/upcoming-feature";

export const metadata = { title: "Workout history" };

export default function Page() {
  return (
    <UpcomingFeature
      title="Workout history"
      description="Every session you've logged."
      icon={History}
      whatYouCanDo={["Browse past sessions by date", "See volume and sets for each workout"]}
      fallback={{ label: "Back to dashboard", href: "/dashboard" }}
    />
  );
}
