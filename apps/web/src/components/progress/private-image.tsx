"use client";

import { useState, type ComponentProps } from "react";

import { api } from "@/lib/api/client";
import { cn } from "@/lib/utils";

/**
 * An <img> for a private, cookie-authenticated photo. If the short-lived session cookie has
 * expired, any API call through the client refreshes it; we make one and retry the image once.
 */
export function PrivateImage({
  src,
  alt,
  className,
  ...props
}: ComponentProps<"img"> & { src: string; alt: string }) {
  const [attempt, setAttempt] = useState(0);
  const [failed, setFailed] = useState(false);

  async function onError() {
    if (attempt > 0) return setFailed(true);
    await api.GET("/api/v1/users/me").catch(() => undefined);
    setAttempt(1);
  }

  if (failed) {
    return (
      <span
        role="img"
        aria-label={`${alt} (couldn't load)`}
        className={cn(
          "flex items-center justify-center bg-muted p-2 text-center text-sm text-muted-foreground",
          className,
        )}
      >
        Photo didn&apos;t load
      </span>
    );
  }
  return (
    // eslint-disable-next-line @next/next/no-img-element -- private, cookie-authenticated bytes; next/image would proxy them
    <img
      {...props}
      src={attempt ? `${src}${src.includes("?") ? "&" : "?"}r=${attempt}` : src}
      alt={alt}
      className={className}
      onError={onError}
    />
  );
}
