import Link from "next/link";

import { cn } from "@/lib/utils";

/** A steel plate seen from above, with a turmeric arc: food and training in one mark. */
export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={cn("size-7", className)} aria-hidden>
      <circle cx="16" cy="16" r="14" fill="var(--leaf)" />
      <circle cx="16" cy="16" r="8.5" fill="none" stroke="var(--plate)" strokeWidth="2.5" />
      <path
        d="M16 7.5a8.5 8.5 0 0 1 8.5 8.5"
        fill="none"
        stroke="var(--turmeric)"
        strokeWidth="2.5"
        strokeLinecap="round"
      />
      <circle cx="16" cy="16" r="2.5" fill="var(--plate)" />
    </svg>
  );
}

export function Logo({ href = "/", className }: { href?: string; className?: string }) {
  return (
    <Link href={href} className={cn("inline-flex items-center gap-2 rounded-md", className)}>
      <LogoMark />
      <span className="font-heading text-xl font-semibold tracking-tight">FitTrack AI</span>
    </Link>
  );
}
