import { ChartLine } from "lucide-react";

import { UpcomingFeature } from "@/components/layout/upcoming-feature";

export const metadata = { title: "Nutrition trends" };

export default function Page() {
  return (
    <UpcomingFeature
      title="Nutrition trends"
      description="How your eating adds up over weeks."
      icon={ChartLine}
      whatYouCanDo={["Daily calories and weekly averages", "Macro split and protein consistency"]}
      fallback={{ label: "Back to dashboard", href: "/dashboard" }}
    />
  );
}
