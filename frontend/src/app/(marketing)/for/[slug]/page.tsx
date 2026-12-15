import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";
import { notFound } from "next/navigation";
import { serverLocale } from "@/lib/i18n-server";
import { cn } from "@/lib/cn";
import { commonCopy, ROLE_PHOTOS, ROLE_SLUGS, type RoleSlug } from "@/lib/marketing/copy/common";
import { rolesCopy } from "@/lib/marketing/copy/roles";
import { PHOTOS } from "@/lib/marketing/photos";
import { CreateWorkspaceButton } from "@/components/marketing/CreateWorkspaceButton";
import { TalkToUsButton } from "@/components/marketing/TalkToUsButton";
import { nightButtonClassName } from "@/components/marketing/night";
import { EYEBROW, INNER } from "@/components/marketing/ui";

type Params = { params: Promise<{ slug: string }> };

export function generateStaticParams() {
  return ROLE_SLUGS.map((slug) => ({ slug }));
}

const known = (slug: string): slug is RoleSlug => (ROLE_SLUGS as string[]).includes(slug);

export async function generateMetadata({ params }: Params): Promise<Metadata> {
  const { slug } = await params;
  if (!known(slug)) return {};
  const r = rolesCopy(await serverLocale()).roles[slug];
  return { title: `${r.title} · IO Driven`, description: r.metaDescription, alternates: { canonical: `/for/${slug}` } };
}

const H2 = "text-[24px] font-semibold tracking-[-0.02em] text-ink md:text-[28px]";

/** A page per role (DESIGN.md §10): a photo hero and key points, then a
 * day with IO Driven (site teams), how a project goes plus the integrator
 * cards (integrators), or the contract, payloads, API and firmware
 * (developers). */
export default async function RolePage({ params }: Params) {
  const { slug } = await params;
  if (!known(slug)) notFound();
  const locale = await serverLocale();
  const c = rolesCopy(locale);
  const common = commonCopy(locale);
  const r = c.roles[slug];
  const photo = PHOTOS[ROLE_PHOTOS[slug]];
  const [primary, secondary] = c.cta[slug];
  const ghost = nightButtonClassName({ kind: "ghost", size: "lg" });

  return (
    <>
      <header className="relative isolate flex min-h-[460px] items-end overflow-hidden text-white">
        <Image src={photo.src} alt={photo.alt[locale]} fill priority sizes="100vw" className="-z-20 object-cover" />
        <div aria-hidden className="absolute inset-0 -z-10 bg-[linear-gradient(90deg,rgba(7,11,22,0.92)_0%,rgba(7,11,22,0.7)_50%,rgba(7,11,22,0.2)_100%),linear-gradient(0deg,rgba(7,11,22,0.8),transparent_60%)]" />
        <div className={cn(INNER, "pb-12 pt-20")}>
          <p className={cn(EYEBROW, "text-night-sky")}>{r.eyebrow}</p>
          <h1 className="max-w-[20ch] text-balance text-[34px] font-semibold leading-[1.04] tracking-[-0.035em] md:text-[52px]">{r.title}</h1>
          <p className="mt-4 max-w-[58ch] text-[17px] leading-[1.6] text-[#d3dbe8]">{common.roles[slug].lead}</p>
          <div className="mt-7 flex flex-wrap gap-2.5">
            {slug === "integrators" ? (
              <TalkToUsButton className={nightButtonClassName({ size: "lg" })}>{primary}</TalkToUsButton>
            ) : (
              <CreateWorkspaceButton />
            )}
            <Link href={slug === "site-teams" ? "/try" : "/hardware"} className={ghost}>
              {secondary}
            </Link>
          </div>
        </div>
      </header>

      <div className={cn(INNER, "pb-24 pt-12")}>
        <h2 className="sr-only">{c.pointsLabel}</h2>
        <div className="grid gap-4 md:grid-cols-3">
          {r.points.map(([t, d]) => (
            <div key={t} data-reveal className="rounded-2xl border border-border bg-surface p-5">
              <h3 className="border-t-2 border-accent pt-3 text-base font-semibold text-ink">{t}</h3>
              <p className="mt-1.5 text-[14.5px] leading-relaxed text-ink-muted">{d}</p>
            </div>
          ))}
        </div>

        {slug === "site-teams" && (
          <section className="mt-16">
            <h2 className={H2}>{c.dayTitle}</h2>
            <ol className="mt-6 grid max-w-[760px] gap-0 border-l-2 border-border pl-6">
              {c.day.map(([time, text]) => (
                <li key={time} className="relative pb-6 last:pb-0">
                  <span aria-hidden className="absolute -left-[31px] top-1.5 h-3 w-3 rounded-full border-2 border-accent bg-surface" />
                  <time className="font-mono text-[13px] text-accent tabular-nums">{time}</time>
                  <p className="mt-0.5 text-ink">{text}</p>
                </li>
              ))}
            </ol>
          </section>
        )}

        {slug === "integrators" && (
          <>
            <section className="mt-16">
              <h2 className={H2}>{c.projectTitle}</h2>
              <ol className="mt-6 grid gap-3 md:grid-cols-5">
                {c.project.map(([t, d], i) => (
                  <li key={t} data-reveal className="rounded-2xl border border-border bg-surface p-4">
                    <span className="grid h-[30px] w-[30px] place-items-center rounded-full border-2 border-accent font-mono text-[13px] font-semibold text-accent">{i + 1}</span>
                    <b className="mt-3 block text-[15px] font-semibold text-ink">{t}</b>
                    <p className="mt-1 text-[13.5px] leading-relaxed text-ink-muted">{d}</p>
                  </li>
                ))}
              </ol>
            </section>
            <section className="mt-16">
              <h2 className={H2}>{c.integratorCardsTitle}</h2>
              <div className="mt-6 grid gap-4 md:grid-cols-2 lg:grid-cols-3">
                {c.integratorCards.map(([t, d]) => (
                  <div key={t} data-reveal className="rounded-2xl border border-border bg-surface p-5 shadow-card">
                    <h3 className="text-base font-semibold text-ink">{t}</h3>
                    <p className="mt-1.5 text-[14.5px] leading-relaxed text-ink-muted">{d}</p>
                  </div>
                ))}
              </div>
            </section>
          </>
        )}

        {slug === "developers" && (
          <section className="mt-16">
            <h2 className={H2}>{c.devTitle}</h2>
            <div className="mt-6 grid grid-cols-1 gap-4 md:grid-cols-2">
              {c.devBlocks.map(([t, d, code]) => (
                <div key={t} data-reveal className="flex min-w-0 flex-col rounded-2xl border border-border bg-surface p-5 shadow-card">
                  <h3 className="text-base font-semibold text-ink">{t}</h3>
                  <p className="mt-1.5 text-[14.5px] leading-relaxed text-ink-muted">{d}</p>
                  <pre className="mt-4 overflow-x-auto rounded-xl bg-night px-4 py-3.5 font-mono text-[12.5px] leading-relaxed text-night-ink">{code}</pre>
                </div>
              ))}
            </div>
          </section>
        )}
      </div>
    </>
  );
}
