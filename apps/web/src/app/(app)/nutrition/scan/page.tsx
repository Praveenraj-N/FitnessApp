import { Camera } from "lucide-react";

import { UpcomingFeature } from "@/components/layout/upcoming-feature";

export const metadata = { title: "Scan food" };

export default function Page() {
  return (
    <UpcomingFeature
      title="Scan food"
      description="Photograph your plate to log it faster."
      icon={Camera}
      whatYouCanDo={[
        "Detect the foods on your plate",
        "Estimate portions you can correct before saving",
        "Nothing is saved until you confirm it",
      ]}
      fallback={{ label: "Back to dashboard", href: "/dashboard" }}
    />
  );
}
