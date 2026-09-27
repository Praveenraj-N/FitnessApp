import { UtensilsCrossed } from "lucide-react";

import { UpcomingFeature } from "@/components/layout/upcoming-feature";

export const metadata = { title: "Saved meals" };

export default function Page() {
  return (
    <UpcomingFeature
      title="Saved meals"
      description="Meals you eat often, ready to log together."
      icon={UtensilsCrossed}
      whatYouCanDo={["Save a combination like rice, dal and curd", "Log the whole meal at once"]}
      fallback={{ label: "Back to dashboard", href: "/dashboard" }}
    />
  );
}
