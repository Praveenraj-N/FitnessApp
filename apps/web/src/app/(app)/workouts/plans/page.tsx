import { ClipboardList } from "lucide-react";

import { UpcomingFeature } from "@/components/layout/upcoming-feature";

export const metadata = { title: "Workout plans" };

export default function Page() {
  return (
    <UpcomingFeature
      title="Workout plans"
      description="Your weekly training split."
      icon={ClipboardList}
      whatYouCanDo={[
        "Start from a 3, 4, 5 or 6-day template",
        "Customise days, exercises, sets and rep ranges",
      ]}
      fallback={{ label: "Back to dashboard", href: "/dashboard" }}
    />
  );
}
