import { Ruler } from "lucide-react";

import { UpcomingFeature } from "@/components/layout/upcoming-feature";

export const metadata = { title: "Measurements" };

export default function Page() {
  return (
    <UpcomingFeature
      title="Measurements"
      description="Waist, chest, arms and more."
      icon={Ruler}
      whatYouCanDo={["Record body measurements", "Chart changes over time"]}
      fallback={{ label: "Back to dashboard", href: "/dashboard" }}
    />
  );
}
