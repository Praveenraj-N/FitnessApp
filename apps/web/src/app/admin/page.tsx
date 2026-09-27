import { Shield } from "lucide-react";

import { UpcomingFeature } from "@/components/layout/upcoming-feature";

export const metadata = { title: "Admin" };

export default function AdminPage() {
  return (
    <UpcomingFeature
      title="Admin"
      description="Run FitTrack: people, content, payments and system health."
      icon={Shield}
      whatYouCanDo={[
        "Users, active users, premium members and revenue at a glance",
        "Manage the food database, exercise library and meal plans",
        "Review payments, subscriptions and the audit log",
        "Check system health and error rates",
      ]}
      fallback={{ label: "Back to dashboard", href: "/dashboard" }}
    />
  );
}
