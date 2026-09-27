import { Crown } from "lucide-react";

import { UpcomingFeature } from "@/components/layout/upcoming-feature";

export const metadata = { title: "Premium" };

export default function Page() {
  return (
    <UpcomingFeature
      title="Premium"
      description="Scanning, coaching and deeper analytics."
      icon={Crown}
      whatYouCanDo={[
        "Scan meals from a photo",
        "Ask FitCoach AI about your data",
        "Advanced analytics and reports",
      ]}
      fallback={{ label: "See plans", href: "/pricing" }}
    />
  );
}
