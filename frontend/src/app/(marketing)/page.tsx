import Image from "next/image";
import Link from "next/link";
import { serverLocale } from "@/lib/i18n-server";
import { cn } from "@/lib/cn";
import { commonCopy, INDUSTRY_PHOTOS, INDUSTRY_SLUGS, ROLE_PHOTOS, ROLE_SLUGS } from "@/lib/marketing/copy/common";
import { homeCopy } from "@/lib/marketing/copy/home";
import { howCopy } from "@/lib/marketing/copy/how";
import { industriesCopy, INDUSTRY_SCENARIO } from "@/lib/marketing/copy/industries";
import { simCopy } from "@/lib/marketing/copy/sim";
import { PHOTOS } from "@/lib/marketing/photos";
import { AnchorRedirect } from "@/components/marketing/AnchorRedirect";
import { CreateWorkspaceButton } from "@/components/marketing/CreateWorkspaceButton";
import { Journey } from "@/components/marketing/Journey";
import { RuleLoopCard } from "@/components/marketing/RuleLoopCard";
import { nightButtonClassName } from "@/components/marketing/night";
import { EYEBROW, H2, INNER } from "@/components/marketing/ui";

/* iodriven.tech home (DESIGN.md §10, site demo G): the night photo hero with
 * the rule card · four figures · What do you run? (an industry per card,
 * rule always visible) · How it works (the connected steps) · the Try it
 * teaser · Who it's for · the three safeguards. The layout adds the header,
 * the close band and the footer. */

export default async function HomePage() {
  const locale = await serverLocale();
  const c = homeCopy(locale);
  const common = commonCopy(locale);
  const ind = industriesCopy(locale);
  const how = howCopy(locale);
  const sim = simCopy(locale);
  const hero = PHOTOS["greenhouse-wide"];

  return (
    <>
      <AnchorRedirect />
      {/* Below lg the hero is tall and narrow, so the landscape photo sits in a
          band behind the headline and fades into the night instead of being
          stretched over the whole section. */}
      <section className="relative isolate flex min-h-[min(760px,92vh)] items-center overflow-hidden bg-night text-night-ink">
        <div className="absolute inset-x-0 top-0 -z-20 h-[min(420px,62vh)] lg:inset-0 lg:h-auto">
          <Image src={hero.src} alt={hero.alt[locale]} fill priority sizes="100vw" className="mkt-kenburns object-cover object-[center_40%]" />
        </div>
        <div aria-hidden className="absolute inset-x-0 top-0 -z-10 h-[min(420px,62vh)] bg-[linear-gradient(180deg,rgba(10,15,31,0.55)_0%,rgba(10,15,31,0.78)_55%,var(--color-night)_100%)] lg:inset-0 lg:h-auto lg:bg-[linear-gradient(90deg,rgba(7,11,22,0.92)_0%,rgba(7,11,22,0.72)_45%,rgba(7,11,22,0.25)_100%),linear-gradient(0deg,rgba(7,11,22,0.7),transparent_40%)]" />
        <div className={cn(INNER, "grid items-center gap-10 py-[72px] lg:grid-cols-[minmax(0,1.1fr)_minmax(0,0.9fr)]")}>
          <div>
            <p className={cn(EYEBROW, "mkt-fade mkt-fade-1 text-night-sky")}>{c.hero.eyebrow}</p>
            {/* One sentence per line below lg: on phones the size follows the
                screen width so the longest ("Your equipment responds.") still
                fits. Beside the rule card (lg+) a long one may wrap. */}
            <h1 className="mkt-fade mkt-fade-2 text-[min(48px,7.6vw)] font-semibold leading-[1.04] tracking-[-0.04em] text-white md:text-[62px] lg:text-balance">
              <span className="block whitespace-nowrap lg:whitespace-normal">{c.hero.line1}</span>
              <span className="block whitespace-nowrap lg:whitespace-normal text-[#a9b6c9]">{c.hero.line2}</span>
              <span className="block whitespace-nowrap lg:whitespace-normal text-[#a9b6c9]">{c.hero.line3}</span>
            </h1>
            <p className="mkt-fade mkt-fade-3 mt-5 max-w-[50ch] text-[17px] leading-[1.6] text-[#d3dbe8]">
              {c.hero.leadBefore}
              <b className="font-semibold text-white">{c.hero.leadBold}</b>
              {c.hero.leadAfter}
            </p>
            <div className="mkt-fade mkt-fade-3 mt-7 flex flex-wrap gap-2.5">
              <CreateWorkspaceButton />
              <Link href="/try" className={nightButtonClassName({ kind: "ghost", size: "lg" })}>
                {c.hero.explore}
              </Link>
            </div>
          </div>
          <RuleLoopCard withLog className="mkt-fade mkt-fade-4" />
        </div>
      </section>

      <div className="bg-night-deep text-night-ink">
        <dl className={cn(INNER, "grid grid-cols-2 gap-4 py-[26px] lg:grid-cols-4")}>
          {c.hero.stats.map(([dt, dd, note]) => (
            <div key={dt}>
              <dt className="text-[12.5px] text-night-dim">{dt}</dt>
              <dd className="mb-0.5 mt-1 font-mono text-[22px] tracking-[-0.02em] text-white tabular-nums md:text-[26px]">{dd}</dd>
              <dd className="m-0 text-[12.5px] text-night-faint">{note}</dd>
            </div>
          ))}
        </dl>
      </div>

      <section className="py-16 md:py-[88px]">
        <div className={INNER}>
          <p className={cn(EYEBROW, "text-accent")}>{c.strip.eyebrow}</p>
          <h2 className={H2}>{c.strip.title}</h2>
          <p className="mt-3.5 max-w-[64ch] text-[16px] leading-[1.65] text-ink-muted">{c.strip.lead}</p>
          <div className="mt-9 grid gap-3.5 sm:grid-cols-2 xl:grid-cols-4">
            {INDUSTRY_SLUGS.map((slug) => {
              const photo = PHOTOS[INDUSTRY_PHOTOS[slug]];
              return (
                <Link key={slug} href={`/industries/${slug}`} data-reveal className="group relative block h-[340px] overflow-hidden rounded-2xl text-white xl:h-[420px]">
                  <Image src={photo.src} alt="" fill sizes="(min-width: 1280px) 290px, (min-width: 640px) 50vw, 100vw" className="object-cover transition-transform duration-500 group-hover:scale-[1.06]" />
                  <span aria-hidden className="absolute inset-0 bg-[linear-gradient(0deg,rgba(7,11,22,0.92)_0%,rgba(7,11,22,0.35)_55%,transparent)]" />
                  <span className="absolute inset-x-5 bottom-5">
                    <small className="font-mono text-[11.5px] uppercase tracking-[0.12em] text-night-sky">{common.industries[slug].tag}</small>
                    <b className="mt-1.5 block text-[20px] leading-tight tracking-[-0.01em]">{common.industries[slug].title}</b>
                    <span className="mt-2.5 block text-[14.5px] leading-normal text-[#d3dbe8]">“{ind.items[slug].rule}”</span>
                    <span className="mt-3 inline-block text-sm font-medium text-night-sky">{c.strip.link}</span>
                  </span>
                </Link>
              );
            })}
          </div>
        </div>
      </section>

      <section className="border-y border-border bg-surface py-16 md:py-[88px]">
        <div className={INNER}>
          <p className={cn(EYEBROW, "text-accent")}>{how.eyebrow}</p>
          <h2 className={H2}>{how.title}</h2>
          <p className="mt-3.5 max-w-[64ch] text-[16px] leading-[1.65] text-ink-muted">{how.homeLead}</p>
          <div className="mt-9">
            <Journey withDetails={false} />
          </div>
          <Link href="/how-it-works" className="mt-6 inline-flex rounded-md border border-border bg-surface-raised px-3.5 py-2 text-sm font-medium text-ink hover:border-ink-muted/50">
            {how.homeLink}
          </Link>
        </div>
      </section>

      <section className="night-bg py-16 text-night-ink md:py-[88px]">
        <div className={cn(INNER, "grid items-center gap-8 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]")}>
          <div>
            <p className={cn(EYEBROW, "text-night-sky")}>{c.teaser.eyebrow}</p>
            <h2 className="max-w-[22ch] text-balance text-[28px] font-semibold leading-[1.1] tracking-[-0.03em] text-white md:text-[40px]">{c.teaser.title}</h2>
            <p className="mt-3.5 max-w-[52ch] text-[16px] leading-[1.65] text-night-muted">{c.teaser.lead}</p>
            <Link href="/try" className={cn(nightButtonClassName({ size: "lg" }), "mt-6")}>
              {c.teaser.open}
            </Link>
          </div>
          <div className="grid grid-cols-2 gap-3">
            {INDUSTRY_SLUGS.map((slug) => {
              const key = INDUSTRY_SCENARIO[slug];
              return (
                <Link key={slug} href={`/try?scenario=${key}`} className="overflow-hidden rounded-[14px] border border-[rgba(148,163,184,0.2)] bg-[rgba(148,163,184,0.08)] text-white hover:border-night-sky">
                  <span className="relative block h-[110px] md:h-[130px]"><Image src={PHOTOS[INDUSTRY_PHOTOS[slug]].src} alt="" fill sizes="(min-width: 1024px) 320px, 50vw" className="object-cover" /></span>
                  <span className="flex justify-between gap-2 p-3 text-sm font-medium">
                    {sim.scenarios[key].title}
                    <span aria-hidden>→</span>
                  </span>
                </Link>
              );
            })}
          </div>
        </div>
      </section>

      <section className="py-16 md:py-[88px]">
        <div className={INNER}>
          <p className={cn(EYEBROW, "text-accent")}>{c.who.eyebrow}</p>
          <h2 className={H2}>{c.who.title}</h2>
          <div className="mt-9 grid gap-4 md:grid-cols-3">
            {ROLE_SLUGS.map((slug) => {
              const r = common.roles[slug];
              return (
                <Link key={slug} href={`/for/${slug}`} data-reveal className="flex flex-col overflow-hidden rounded-[18px] border border-border bg-surface text-ink shadow-card transition-transform hover:-translate-y-0.5">
                  <span className="relative block h-[200px]"><Image src={PHOTOS[ROLE_PHOTOS[slug]].src} alt="" fill sizes="(min-width: 768px) 380px, 100vw" className="object-cover" /></span>
                  <span className="grid gap-1.5 px-5 pb-5 pt-[18px]">
                    <small className="font-mono text-[12px] uppercase tracking-[0.12em] text-accent">{r.short}</small>
                    <b className="text-[18px] tracking-[-0.01em]">{r.nav}</b>
                    <span className="text-[14.5px] text-ink-muted">{r.lead}</span>
                    <span className="mt-1 text-[14.5px] font-medium text-accent">{c.who.link}</span>
                  </span>
                </Link>
              );
            })}
          </div>
        </div>
      </section>

      <section className="border-t border-border bg-surface py-16 md:py-[88px]">
        <div className={INNER}>
          <p className={cn(EYEBROW, "text-accent")}>{how.safety.eyebrow}</p>
          <h2 className={H2}>{how.safety.title}</h2>
          <p className="mt-3.5 max-w-[64ch] text-[16px] leading-[1.65] text-ink-muted">{how.safety.homeNote}</p>
          <div className="mt-8 grid gap-7 md:grid-cols-3">
            {how.safety.cards.map(([title, body]) => (
              <div key={title} data-reveal>
                <h3 className="border-t-2 border-accent pt-3.5 text-base font-semibold text-ink">{title}</h3>
                <p className="mt-1.5 text-[14.5px] leading-relaxed text-ink-muted">{body}</p>
              </div>
            ))}
          </div>
          <Link href="/how-it-works#safety" className="mt-7 inline-flex rounded-md border border-border bg-surface-raised px-3.5 py-2 text-sm font-medium text-ink hover:border-ink-muted/50">
            {how.safety.homeLink}
          </Link>
        </div>
      </section>
    </>
  );
}
