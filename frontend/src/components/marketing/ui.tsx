import type { ReactNode } from "react";
import { cn } from "@/lib/cn";

/* Shared building blocks for the public pages (DESIGN.md §10). */

export const INNER = "mx-auto w-full max-w-[1180px] px-4 md:px-6";
export const EYEBROW = "mb-3 font-mono text-[12px] uppercase tracking-[0.14em]";
export const H2 = "max-w-[24ch] text-balance text-[28px] font-semibold leading-[1.1] tracking-[-0.03em] text-ink md:text-[40px]";

/** The title block at the top of a light page: eyebrow, the page's h1, one lead sentence. */
export function PageHead({ eyebrow, title, lead, children }: { eyebrow: string; title: string; lead?: ReactNode; children?: ReactNode }) {
  return (
    <header className={cn(INNER, "pb-2 pt-14 md:pt-16")}>
      <p className={cn(EYEBROW, "text-accent")}>{eyebrow}</p>
      <h1 className="max-w-[22ch] text-balance text-[34px] font-semibold leading-[1.05] tracking-[-0.035em] text-ink md:text-[52px]">{title}</h1>
      {lead && <p className="mt-4 max-w-[64ch] text-[17px] leading-[1.65] text-ink-muted">{lead}</p>}
      {children}
    </header>
  );
}

/** A page section: eyebrow, h2, an optional note, then its content. */
export function Section({ id, eyebrow, title, note, alt, className, children }: { id?: string; eyebrow: string; title: string; note?: ReactNode; alt?: boolean; className?: string; children: ReactNode }) {
  return (
    <section id={id} className={cn("scroll-mt-20 py-16 md:py-[88px]", alt && "border-y border-border bg-surface", className)}>
      <div className={INNER}>
        <p className={cn(EYEBROW, "text-accent")}>{eyebrow}</p>
        <h2 className={H2}>{title}</h2>
        {note && <p className="mt-3.5 max-w-[64ch] text-[16px] leading-[1.65] text-ink-muted">{note}</p>}
        <div className="mt-9">{children}</div>
      </div>
    </section>
  );
}
