import { Activity } from "lucide-react";

import { UpcomingFeature } from "@/components/layout/upcoming-feature";

export const metadata = { title: "Exercise library" };

export default function Page() {
  return (
    <UpcomingFeature
      title="Exercise library"
      description="How to do each exercise safely."
      icon={Activity}
      whatYouCanDo={[
        "Filter by muscle group, equipment and difficulty",
        "Step-by-step instructions and safety notes",
      ]}
      fallback={{ label: "Back to dashboard", href: "/dashboard" }}
    />
  );
}
