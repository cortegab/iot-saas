import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";
import { serverLocale } from "@/lib/i18n-server";
import { commonCopy, INDUSTRY_PHOTOS, INDUSTRY_SLUGS } from "@/lib/marketing/copy/common";
import { industriesCopy } from "@/lib/marketing/copy/industries";
import { PHOTOS } from "@/lib/marketing/photos";
import { INNER, PageHead } from "@/components/marketing/ui";

export async function generateMetadata(): Promise<Metadata> {
  const c = industriesCopy(await serverLocale());
  return { title: c.overview.metaTitle, description: c.overview.lead, alternates: { canonical: "/industries" } };
}

/** The industries overview (DESIGN.md §10): a photo card per industry, two by two. */
export default async function IndustriesPage() {
  const locale = await serverLocale();
  const c = industriesCopy(locale);
  const common = commonCopy(locale);
  return (
    <>
      <PageHead eyebrow={c.overview.eyebrow} title={c.overview.title} lead={c.overview.lead} />
      <div className={`${INNER} grid gap-4 pb-24 pt-8 md:grid-cols-2`}>
        {INDUSTRY_SLUGS.map((slug, i) => (
          <Link key={slug} href={`/industries/${slug}`} data-reveal className="flex flex-col overflow-hidden rounded-[18px] border border-border bg-surface text-ink shadow-card transition-transform hover:-translate-y-0.5">
            <span className="relative block h-[260px]">
              <Image src={PHOTOS[INDUSTRY_PHOTOS[slug]].src} alt="" fill priority={i < 2} sizes="(min-width: 768px) 570px, 100vw" className="object-cover" />
            </span>
            <span className="grid gap-1.5 px-[18px] pb-[18px] pt-4">
              <small className="font-mono text-[12px] uppercase tracking-[0.12em] text-accent">{common.industries[slug].tag}</small>
              <b className="text-[18px] tracking-[-0.01em]">{common.industries[slug].title}</b>
              <span className="text-[14.5px] text-ink-muted">{c.items[slug].problem}</span>
              <span className="mt-1 text-[14.5px] font-medium text-accent">{c.overview.cardLink}</span>
            </span>
          </Link>
        ))}
      </div>
    </>
  );
}
