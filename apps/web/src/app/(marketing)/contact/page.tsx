import type { Metadata } from "next";

import { ProsePage } from "@/components/marketing/prose-page";
import { siteConfig } from "@/config/site";

export const metadata: Metadata = { title: "Contact" };

export default function ContactPage() {
  return (
    <ProsePage
      title="Contact"
      intro="Questions, bug reports, data requests or feedback: we read every message."
    >
      <p>
        Email <a href={`mailto:${siteConfig.contactEmail}`}>{siteConfig.contactEmail}</a>.
      </p>
      <p>
        For account deletion or a copy of your data, write from the email address on your account so we can
        confirm it&apos;s you.
      </p>
    </ProsePage>
  );
}
