import type { ReactNode } from "react";

/** Long-form text pages (about, privacy, terms). Keeps line length readable. */
export function ProsePage({
  title,
  intro,
  children,
}: {
  title: string;
  intro?: ReactNode;
  children: ReactNode;
}) {
  return (
    <article className="mx-auto max-w-3xl px-4 py-12 md:px-8 md:py-20">
      <h1 className="text-5xl">{title}</h1>
      {intro && <div className="mt-4 text-lg text-muted-foreground">{intro}</div>}
      <div className="mt-10 grid max-w-[68ch] gap-4 [&_a]:font-semibold [&_a]:text-primary [&_a]:underline [&_a]:underline-offset-4 [&_h2]:mt-6 [&_h2]:text-3xl [&_li]:ml-5 [&_li]:list-disc [&_ul]:grid [&_ul]:gap-1.5">
        {children}
      </div>
    </article>
  );
}
