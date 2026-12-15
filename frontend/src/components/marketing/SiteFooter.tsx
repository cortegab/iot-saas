import Link from "next/link";
import type { Locale } from "@iodriven/shared/i18n";
import { BrandMark } from "@/components/brand/BrandMark";
import { LanguageSwitch } from "@/components/LanguageSwitch";
import { cn } from "@/lib/cn";
import { commonCopy } from "@/lib/marketing/copy/common";
import { CreateWorkspaceButton } from "./CreateWorkspaceButton";
import { TalkToUsButton } from "./TalkToUsButton";
import { nightButtonClassName } from "./night";

const INNER = "mx-auto w-full max-w-[1180px] px-4 md:px-6";

/** The night close that ends every public page (DESIGN.md §10). */
export function CloseBand({ locale }: { locale: Locale }) {
  const c = commonCopy(locale);
  return (
    <section className="night-close py-16 text-center text-white md:py-[88px]">
      <div className={INNER}>
        <h2 className="mx-auto max-w-[22ch] text-balance text-[28px] font-semibold leading-[1.1] tracking-[-0.03em] md:text-[40px]">{c.close.title}</h2>
        <p className="mt-3 text-[16px] text-night-muted">{c.close.body}</p>
        <div className="mt-7 flex flex-wrap justify-center gap-2.5">
          <CreateWorkspaceButton />
          <TalkToUsButton className={nightButtonClassName({ kind: "ghost", size: "lg" })}>{c.nav.talk}</TalkToUsButton>
        </div>
      </div>
    </section>
  );
}

/** The public site's footer: the mark, the main pages, credits, privacy and the language switch. */
export function SiteFooter({ locale }: { locale: Locale }) {
  const c = commonCopy(locale);
  const links: [string, string][] = [
    ["/industries", c.nav.industries],
    ["/try", c.footer.tryIt],
    ["/how-it-works", c.nav.how],
    ["/hardware", c.nav.devices],
    ["/deployment", c.nav.deployment],
    ["/photo-credits", c.footer.credits],
    ["/privacy", c.footer.privacy],
  ];
  return (
    <footer className="bg-night-deep text-[13px] text-night-faint">
      <div className={cn(INNER, "flex flex-wrap items-center justify-between gap-x-6 gap-y-4 py-7")}>
        <span className="flex flex-col gap-1">
          <span className="flex items-center gap-2 font-semibold text-night-ink">
            <BrandMark size={18} />
            iodriven.tech
          </span>
          <span>{c.footer.tagline}</span>
        </span>
        <nav aria-label={c.footer.label} className="flex flex-wrap gap-x-4 gap-y-2">
          {links.map(([href, label]) => (
            <Link key={href} href={href} className="underline-offset-2 hover:text-night-ink hover:underline">
              {label}
            </Link>
          ))}
        </nav>
        <span className="flex items-center gap-4">
          <LanguageSwitch tone="night" />
          <span>© 2026 IO Driven</span>
        </span>
      </div>
    </footer>
  );
}
