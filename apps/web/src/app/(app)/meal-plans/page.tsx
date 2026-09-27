import { Salad } from "lucide-react";

import { UpcomingFeature } from "@/components/layout/upcoming-feature";

export const metadata = { title: "Meal plans" };

export default function Page() {
  return (
    <UpcomingFeature
      title="Meal plans"
      description="Ready-made plans you can adapt."
      icon={Salad}
      whatYouCanDo={[
        "High-protein, vegetarian and Indian plans",
        "Swap any food and keep your totals in view",
      ]}
      fallback={{ label: "Back to dashboard", href: "/dashboard" }}
    />
  );
}
