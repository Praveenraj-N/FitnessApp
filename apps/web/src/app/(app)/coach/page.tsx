import { Bot } from "lucide-react";

import { UpcomingFeature } from "@/components/layout/upcoming-feature";

export const metadata = { title: "FitCoach AI" };

export default function Page() {
  return (
    <UpcomingFeature
      title="FitCoach AI"
      description="Ask questions about your own training and food."
      icon={Bot}
      whatYouCanDo={["Answers based on your logged data", "General guidance only, not medical advice"]}
      fallback={{ label: "Back to dashboard", href: "/dashboard" }}
    />
  );
}
