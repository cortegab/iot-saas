import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";
import { notFound } from "next/navigation";
import { serverLocale } from "@/lib/i18n-server";
import { cn } from "@/lib/cn";
import { commonCopy, INDUSTRY_PHOTOS, INDUSTRY_SLUGS, type IndustrySlug } from "@/lib/marketing/copy/common";
import { industriesCopy, INDUSTRY_SCENARIO } from "@/lib/marketing/copy/industries";
import { PHOTOS } from "@/lib/marketing/photos";
import { CreateWorkspaceButton } from "@/components/marketing/CreateWorkspaceButton";
import { Faq } from "@/components/marketing/Faq";
import { RuleSandbox } from "@/components/marketing/RuleSandbox";
import { StatusChip } from "@/components/marketing/StatusChip";
import { TalkToUsButton } from "@/components/marketing/TalkToUsButton";
import { EYEBROW, H2, INNER } from "@/components/marketing/ui";
import { buttonClassName } from "@/components/ui/Button";

type Params = { params: Promise<{ slug: string }> };

export function generateStaticParams() {
  return INDUSTRY_SLUGS.map((slug) => ({ slug }));
}

const known = (slug: string): slug is IndustrySlug => (INDUSTRY_SLUGS as string[]).includes(slug);

export async function generateMetadata({ params }: Params): Promise<Metadata> {
  const { slug } = await params;
  if (!known(slug)) return {};
  const locale = await serverLocale();
  return {
    title: `${commonCopy(locale).industries[slug].title} · IO Driven`,
    description: `${industriesCopy(locale).items[slug].problem} ${industriesCopy(locale).items[slug].solution}`,
    alternates: { canonical: `/industries/${slug}` },
  };
}

/** One industry (DESIGN.md §10): a night photo banner, the problem / what
 * IO Driven does / what you get, its rule running in the simulation, what
 * you need (with SCOPE.md statuses), three questions, the other industries. */
export default async function IndustryPage({ params }: Params) {
  const { slug } = await params;
  if (!known(slug)) notFound();
  const locale = await serverLocale();
  const c = industriesCopy(locale);
  const common = commonCopy(locale);
  const item = c.items[slug];
  const title = common.industries[slug].title;
  const photo = PHOTOS[INDUSTRY_PHOTOS[slug]];
  const scenario = INDUSTRY_SCENARIO[slug];

  return (
    <>
      <div className="relative isolate flex min-h-[400px] items-end overflow-hidden text-white md:min-h-[440px]">
        <Image src={photo.src} alt={photo.alt[locale]} fill priority sizes="100vw" className="mkt-kenburns -z-20 object-cover" />
        <div aria-hidden className="absolute inset-0 -z-10 bg-[linear-gradient(90deg,rgba(7,11,22,0.88)_0%,rgba(7,11,22,0.55)_50%,rgba(7,11,22,0.15)_100%),linear-gradient(0deg,rgba(7,11,22,0.75),transparent_55%)]" />
        <div className={cn(INNER, "pb-10 pt-[72px]")}>
          <nav aria-label={c.page.crumbs} className="mb-[18px] text-[13px] text-[#c9d3e2]">
            <Link href="/industries" className="text-white underline underline-offset-2">
              {c.page.crumbs}
            </Link>{" "}
            / {title}
          </nav>
          <p className={cn(EYEBROW, "text-night-sky")}>{common.industries[slug].tag}</p>
          <h1 className="text-[36px] font-semibold leading-[1.02] tracking-[-0.04em] md:text-[60px]">{title}</h1>
        </div>
      </div>

      <div className={cn(INNER, "pb-24 pt-10")}>
        <div className="grid gap-4 md:grid-cols-3">
          {([[c.page.problem, item.problem], [c.page.solution, item.solution], [c.page.benefit, item.benefit]] as const).map(([k, v]) => (
            <div key={k} data-reveal className="rounded-2xl border border-border bg-surface p-5">
              <p className="font-mono text-[12px] uppercase tracking-[0.12em] text-accent">{k}</p>
              <p className="mt-2.5 text-ink">{v}</p>
            </div>
          ))}
        </div>

        <section className="mt-14">
          <p className={cn(EYEBROW, "text-accent")}>{c.page.simEyebrow}</p>
          <h2 className={H2}>{c.page.simTitle}</h2>
          <p className="mb-5 mt-3 max-w-[70ch] rounded-xl bg-accent-muted px-4 py-3.5 text-[16px] text-accent-strong">“{item.rule}”</p>
          <RuleSandbox initial={scenario} />
          <Link href={`/try?scenario=${scenario}`} className="mt-3 inline-block text-sm font-medium text-accent hover:underline">
            {c.page.tryFull} →
          </Link>
        </section>

        <section className="mt-14 grid items-start gap-10 lg:grid-cols-2">
          <div>
            <p className={cn(EYEBROW, "text-accent")}>{c.page.needsEyebrow}</p>
            <h2 className="text-[22px] font-semibold tracking-[-0.02em] text-ink">{c.page.needsTitle}</h2>
            <div className="mt-5 grid gap-4">
              {item.needs.map(([group, parts]) => (
                <div key={group}>
                  <h3 className="mb-2 font-mono text-[12px] uppercase tracking-[0.12em] text-ink-muted">{group}</h3>
                  <ul className="border-t border-border">
                    {parts.map(([name, status, detail]) => (
                      <li key={name} className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-4 gap-y-1 border-b border-border py-3">
                        <span className="text-ink">{name}</span>
                        <StatusChip status={status} label={c.status[status]} />
                        {detail && <small className="text-[13.5px] text-ink-muted">{detail}</small>}
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
            <p className="mt-3 text-sm text-ink-muted">
              {c.page.needsFoot[0]}{" "}
              <Link href="/hardware" className="text-accent underline underline-offset-2">
                {c.page.needsFoot[1]}
              </Link>{" "}
              {c.page.needsFoot[2]} <TalkToUsButton className="text-accent underline underline-offset-2">{c.page.needsFoot[3]}</TalkToUsButton>.
            </p>
          </div>
          <div>
            <p className={cn(EYEBROW, "text-accent")}>{c.page.faqEyebrow}</p>
            <h2 className="mb-5 text-[22px] font-semibold tracking-[-0.02em] text-ink">{c.page.faqTitle(title)}</h2>
            <Faq items={item.faq} />
            <div className="mt-5 flex flex-wrap gap-2.5">
              <CreateWorkspaceButton tone="light" />
              <TalkToUsButton className={buttonClassName({ variant: "secondary" })}>{c.page.talk}</TalkToUsButton>
            </div>
          </div>
        </section>

        <section className="mt-14">
          <h2 className="mb-4 text-[22px] font-semibold tracking-[-0.02em] text-ink">{c.page.others}</h2>
          <div className="grid gap-4 sm:grid-cols-3">
            {INDUSTRY_SLUGS.filter((o) => o !== slug).map((o) => (
              <Link key={o} href={`/industries/${o}`} className="font-medium text-ink hover:text-accent">
                <span className="relative mb-2 block h-[150px] overflow-hidden rounded-xl">
                  <Image src={PHOTOS[INDUSTRY_PHOTOS[o]].src} alt="" fill sizes="(min-width: 640px) 380px, 100vw" className="object-cover" />
                </span>
                {common.industries[o].title}
              </Link>
            ))}
          </div>
        </section>
      </div>
    </>
  );
}
