import { Trophy } from "lucide-react";

import { UpcomingFeature } from "@/components/layout/upcoming-feature";

export const metadata = { title: "Personal records" };

export default function Page() {
  return (
    <UpcomingFeature
      title="Personal records"
      description="Your best lifts, tracked automatically."
      icon={Trophy}
      whatYouCanDo={[
        "Heaviest weight, most reps and estimated 1RM per exercise",
        "A timeline of every record you set",
      ]}
      fallback={{ label: "Back to dashboard", href: "/dashboard" }}
    />
  );
}
