import { Plus } from "lucide-react";

import { UpcomingFeature } from "@/components/layout/upcoming-feature";

export const metadata = { title: "Add food" };

export default function Page() {
  return (
    <UpcomingFeature
      title="Add food"
      description="Search for a dish and log a portion."
      icon={Plus}
      whatYouCanDo={[
        "Search Indian dishes like idli, dosa, sambar and biryani",
        "Pick a serving such as 1 medium idli or 1 ladle",
        "Log recent and favourite foods in seconds",
      ]}
      fallback={{ label: "Back to dashboard", href: "/dashboard" }}
    />
  );
}
