"use client";

import { Button } from "@/components/ui/button";

export default function ErrorPage({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <main id="main" className="mx-auto grid max-w-lg gap-4 px-4 py-20">
      <h1 className="text-5xl">This page hit a problem</h1>
      <p className="text-muted-foreground">
        It&apos;s been logged. Try again, and if it keeps happening, reload the app.
      </p>
      <Button size="lg" className="justify-self-start" onClick={reset}>
        Try again
      </Button>
    </main>
  );
}
