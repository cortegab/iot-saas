import type { Metadata } from "next";
import { serverLocale } from "@/lib/i18n-server";
import { cn } from "@/lib/cn";
import { howCopy } from "@/lib/marketing/copy/how";
import { Faq } from "@/components/marketing/Faq";
import { Journey } from "@/components/marketing/Journey";
import { SafetySwitches } from "@/components/marketing/SafetySwitches";
import { EYEBROW, H2, INNER, PageHead } from "@/components/marketing/ui";

export async function generateMetadata(): Promise<Metadata> {
  const c = howCopy(await serverLocale());
  return { title: c.metaTitle, description: c.metaDescription, alternates: { canonical: "/how-it-works" } };
}

/** How it works (DESIGN.md §10): the four connected steps with technical
 * details, the safeguards as switches over one noisy reading, and the FAQ. */
export default async function HowItWorksPage() {
  const c = howCopy(await serverLocale());
  return (
    <>
      <PageHead eyebrow={c.eyebrow} title={c.title} lead={c.lead} />
      <div className={cn(INNER, "pb-6 pt-12")}>
        <Journey />
      </div>

      <section id="safety" className="scroll-mt-20 py-16 md:py-[88px]">
        <div className={INNER}>
          <p className={cn(EYEBROW, "text-accent")}>{c.safety.eyebrow}</p>
          <h2 className={H2}>{c.safety.title}</h2>
          <p className="mb-8 mt-3.5 max-w-[64ch] text-[16px] leading-[1.65] text-ink-muted">{c.safety.note}</p>
          <SafetySwitches />
          <p className="mt-4 max-w-[70ch] text-[13.5px] text-ink-muted">{c.safety.disclaimer}</p>
        </div>
      </section>

      <section id="faq" className="scroll-mt-20 border-t border-border bg-surface py-16 md:py-[88px]">
        <div className={cn(INNER, "grid gap-12 lg:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)]")}>
          <div>
            <p className={cn(EYEBROW, "text-accent")}>{c.faq.eyebrow}</p>
            <h2 className={H2}>{c.faq.title}</h2>
          </div>
          <Faq items={c.faq.items} firstOpen />
        </div>
      </section>
    </>
  );
}
