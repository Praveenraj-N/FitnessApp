import { ChartLine } from "lucide-react";

import { UpcomingFeature } from "@/components/layout/upcoming-feature";

export const metadata = { title: "Progress trends" };

export default function Page() {
  return (
    <UpcomingFeature
      title="Progress trends"
      description="Body, training and nutrition together."
      icon={ChartLine}
      whatYouCanDo={["Goal progress at a glance", "Training consistency and strength trends"]}
      fallback={{ label: "Back to dashboard", href: "/dashboard" }}
    />
  );
}
