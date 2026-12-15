import type { Metadata } from "next";
import Image from "next/image";
import { serverLocale } from "@/lib/i18n-server";
import { commonCopy } from "@/lib/marketing/copy/common";
import { PHOTOS } from "@/lib/marketing/photos";
import { INNER, PageHead } from "@/components/marketing/ui";

export async function generateMetadata(): Promise<Metadata> {
  const c = commonCopy(await serverLocale());
  return { title: `${c.credits.title} · IO Driven`, description: c.credits.lead, alternates: { canonical: "/photo-credits" } };
}

/** Every photograph on the public site with its author and licence
 * (DESIGN.md §10): CC BY and CC BY-SA require this credit. */
export default async function PhotoCreditsPage() {
  const locale = await serverLocale();
  const c = commonCopy(locale);
  return (
    <>
      <PageHead eyebrow={c.credits.eyebrow} title={c.credits.title} lead={c.credits.lead} />
      <div className={`${INNER} pb-24 pt-8`}>
        <ul className="grid gap-3">
          {Object.entries(PHOTOS).map(([key, p]) => (
            <li key={key} className="grid grid-cols-[96px_minmax(0,1fr)] items-center gap-4 rounded-xl border border-border bg-surface p-3">
              <Image src={p.src} alt="" width={96} height={64} className="h-16 w-24 rounded-lg object-cover" />
              <div className="text-sm">
                <p className="text-ink">{p.alt[locale]}</p>
                <p className="mt-1 text-ink-muted">
                  {p.credit.author} · {p.credit.licence} ·{" "}
                  <a href={p.credit.url} className="text-accent hover:underline" rel="noopener" target="_blank">
                    {c.credits.source}
                  </a>
                </p>
              </div>
            </li>
          ))}
        </ul>
      </div>
    </>
  );
}
