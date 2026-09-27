import Link from "next/link";

import { Logo } from "@/components/brand/logo";
import { buttonVariants } from "@/components/ui/button";

export default function NotFound() {
  return (
    <main id="main" className="mx-auto grid max-w-lg gap-4 px-4 py-20">
      <Logo />
      <h1 className="mt-6 text-5xl">Page not found</h1>
      <p className="text-muted-foreground">The link may be old or mistyped.</p>
      <Link href="/" className={buttonVariants({ size: "lg" }) + " justify-self-start"}>
        Go to the home page
      </Link>
    </main>
  );
}
