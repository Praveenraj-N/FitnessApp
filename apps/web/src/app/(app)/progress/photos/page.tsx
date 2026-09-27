import { Images } from "lucide-react";

import { UpcomingFeature } from "@/components/layout/upcoming-feature";

export const metadata = { title: "Progress photos" };

export default function Page() {
  return (
    <UpcomingFeature
      title="Progress photos"
      description="Private front, side and back photos."
      icon={Images}
      whatYouCanDo={[
        "Photos are private to you by default",
        "Compare dates side by side",
        "Download or delete any photo",
      ]}
      fallback={{ label: "Back to dashboard", href: "/dashboard" }}
    />
  );
}
