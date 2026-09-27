import { BookOpen } from "lucide-react";

import { UpcomingFeature } from "@/components/layout/upcoming-feature";

export const metadata = { title: "Food diary" };

export default function Page() {
  return (
    <UpcomingFeature
      title="Food diary"
      description="Everything you've eaten, meal by meal."
      icon={BookOpen}
      whatYouCanDo={[
        "Log breakfast, lunch, dinner and snacks",
        "See calories and macros against your targets",
        "Repeat yesterday's meals in one tap",
      ]}
      fallback={{ label: "Back to dashboard", href: "/dashboard" }}
    />
  );
}
