"use client";

import Image from "next/image";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { ChevronDown, Menu, X } from "lucide-react";
import { BrandMark } from "@/components/brand/BrandMark";
import { LanguageSwitch } from "@/components/LanguageSwitch";
import { cn } from "@/lib/cn";
import { useLocale } from "@/lib/i18n";
import { commonCopy, INDUSTRY_PHOTOS, INDUSTRY_SLUGS, ROLE_PHOTOS, ROLE_SLUGS } from "@/lib/marketing/copy/common";
import { PHOTOS } from "@/lib/marketing/photos";
import { CreateWorkspaceButton } from "./CreateWorkspaceButton";
import { EnterButton } from "./EnterButton";

/* The public site's header (DESIGN.md §10): night in both themes, on every
 * public page. Industries and Who it's for open photo menus; below xl the
 * links move into the Menu panel. Menus close on Escape, an outside click
 * and navigation. */

const INNER = "mx-auto w-full max-w-[1180px] px-4 md:px-6";
const LINK = "whitespace-nowrap rounded-lg px-2 py-2 text-sm text-[#b8c4d6] hover:bg-[rgba(148,163,184,0.12)] hover:text-white aria-[current=page]:bg-[rgba(148,163,184,0.12)] aria-[current=page]:text-white";
const PANEL = "absolute left-0 top-[calc(100%+8px)] z-50 rounded-[14px] border border-[rgba(148,163,184,0.22)] bg-[#0f172b] p-2 shadow-[0_24px_50px_-12px_rgba(0,0,0,0.6)]";

/** Closes `open` on Escape (returning focus to `button`) and on a pointer down outside `root`. */
function useDismiss(open: boolean, close: () => void, root: React.RefObject<HTMLElement | null>, button: React.RefObject<HTMLButtonElement | null>) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        close();
        button.current?.focus();
      }
    };
    const onDown = (e: PointerEvent) => {
      if (!root.current?.contains(e.target as Node)) close();
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("pointerdown", onDown);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("pointerdown", onDown);
    };
  }, [open, close, root, button]);
}

function NavMenu({ id, label, current, panelClassName, children }: { id: string; label: string; current: boolean; panelClassName?: string; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const pathname = usePathname();
  useEffect(() => setOpen(false), [pathname]);
  useDismiss(open, () => setOpen(false), root, button);
  return (
    <div ref={root} className="relative">
      <button
        ref={button}
        type="button"
        aria-expanded={open}
        aria-controls={id}
        aria-current={current ? "page" : undefined}
        onClick={() => setOpen((v) => !v)}
        className={cn(LINK, "inline-flex items-center gap-1")}
      >
        {label}
        <ChevronDown aria-hidden size={14} className={cn("transition-transform", open && "rotate-180")} />
      </button>
      <div id={id} hidden={!open} onClick={(e) => (e.target as HTMLElement).closest("a") && setOpen(false)} className={cn(PANEL, panelClassName)}>
        {children}
      </div>
    </div>
  );
}

export function SiteHeader() {
  const locale = useLocale();
  const c = commonCopy(locale);
  const pathname = usePathname();
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRoot = useRef<HTMLDivElement>(null);
  const menuButton = useRef<HTMLButtonElement>(null);
  useEffect(() => setMenuOpen(false), [pathname]);
  useDismiss(menuOpen, () => setMenuOpen(false), menuRoot, menuButton);

  const here = (prefix: string) => pathname === prefix || pathname.startsWith(`${prefix}/`);
  const links: [string, string][] = [
    ["/how-it-works", c.nav.how],
    ["/hardware", c.nav.devices],
    ["/deployment", c.nav.deployment],
  ];

  return (
    <header ref={menuRoot} className="sticky top-0 z-40 border-b border-[rgba(148,163,184,0.14)] bg-[rgba(9,13,27,0.86)] backdrop-blur-md">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-50 focus:rounded-md focus:bg-white focus:px-3 focus:py-2 focus:text-ink">
        {c.nav.skip}
      </a>
      <div className={cn(INNER, "flex h-[62px] items-center gap-2")}>
        <Link href="/" className="flex shrink-0 items-center gap-2.5 whitespace-nowrap text-[18px] font-bold tracking-[-0.01em] text-white">
          <BrandMark />
          {/* Narrow phones keep the mark only, so sign-in and the menu fit. */}
          <span className="max-[419px]:sr-only">IO Driven</span>
        </Link>

        <nav aria-label={c.nav.label} className="hidden items-center xl:flex">
          <NavMenu id="nav-industries" label={c.nav.industries} current={here("/industries")} panelClassName="w-[720px] -left-10">
            <div className="grid grid-cols-4 gap-2">
              {INDUSTRY_SLUGS.map((slug) => {
                const photo = PHOTOS[INDUSTRY_PHOTOS[slug]];
                return (
                  <Link key={slug} href={`/industries/${slug}`} className="overflow-hidden rounded-[10px] border border-[rgba(148,163,184,0.16)] text-[#e6edf7] hover:border-night-sky hover:bg-[rgba(148,163,184,0.08)]">
                    <span className="relative block h-[100px]"><Image src={photo.src} alt="" fill sizes="180px" className="object-cover" /></span>
                    <span className="block px-2.5 pb-2.5 pt-2 text-sm font-medium">
                      {c.industries[slug].title}
                      <small className="block truncate text-[12.5px] font-normal text-night-dim">{c.industries[slug].watches}</small>
                    </span>
                  </Link>
                );
              })}
              <Link href="/industries" className="col-span-4 rounded-[10px] border border-[rgba(148,163,184,0.16)] p-2.5 text-center text-sm font-medium text-night-sky hover:bg-[rgba(148,163,184,0.08)]">
                {c.nav.allIndustries} →
              </Link>
            </div>
          </NavMenu>
          <Link href="/how-it-works" aria-current={here("/how-it-works") ? "page" : undefined} className={LINK}>
            {c.nav.how}
          </Link>
          <NavMenu id="nav-who" label={c.nav.who} current={here("/for")} panelClassName="w-[360px]">
            <div className="grid gap-0.5">
              {ROLE_SLUGS.map((slug) => (
                <Link key={slug} href={`/for/${slug}`} className="flex items-center gap-3 rounded-[10px] p-2 text-sm text-[#e6edf7] hover:bg-[rgba(148,163,184,0.12)]">
                  <Image src={PHOTOS[ROLE_PHOTOS[slug]].src} alt="" width={64} height={44} className="h-11 w-16 shrink-0 rounded-lg object-cover" />
                  <span>
                    {c.roles[slug].nav}
                    <small className="block text-[12.5px] text-night-dim">{c.roles[slug].short}</small>
                  </span>
                </Link>
              ))}
            </div>
          </NavMenu>
          {links.slice(1).map(([href, label]) => (
            <Link key={href} href={href} aria-current={here(href) ? "page" : undefined} className={LINK}>
              {label}
            </Link>
          ))}
          <Link href="/try" aria-current={here("/try") ? "page" : undefined} className={cn(LINK, "text-night-amber hover:text-night-amber aria-[current=page]:text-night-amber")}>
            {c.nav.try}
          </Link>
        </nav>

        <div className="ml-auto flex shrink-0 items-center gap-1.5">
          <LanguageSwitch tone="night" className="max-sm:hidden" />
          <EnterButton />
          <span className="max-md:hidden">
            <CreateWorkspaceButton size="md" />
          </span>
          <button
            ref={menuButton}
            type="button"
            aria-label={c.nav.menu}
            aria-expanded={menuOpen}
            aria-controls="site-menu"
            onClick={() => setMenuOpen((v) => !v)}
            className="night-ghost inline-flex h-[38px] w-[38px] items-center justify-center rounded-[10px] xl:hidden"
          >
            {menuOpen ? <X size={18} /> : <Menu size={18} />}
          </button>
        </div>
      </div>

      <nav
        id="site-menu"
        aria-label={c.nav.label}
        hidden={!menuOpen}
        className="absolute inset-x-0 top-full max-h-[calc(100dvh-62px)] overflow-y-auto border-b border-[rgba(148,163,184,0.14)] bg-[#090d1b] shadow-[0_18px_40px_rgba(0,0,0,0.35)] xl:hidden"
      >
        <div className={cn(INNER, "grid gap-6 py-4 sm:grid-cols-3")}>
          <MenuGroup title={c.nav.industries}>
            {INDUSTRY_SLUGS.map((slug) => (
              <MenuLink key={slug} href={`/industries/${slug}`} current={here(`/industries/${slug}`)}>
                {c.industries[slug].title}
              </MenuLink>
            ))}
            <MenuLink href="/industries" current={pathname === "/industries"}>
              {c.nav.allIndustries}
            </MenuLink>
          </MenuGroup>
          <MenuGroup title={c.nav.who}>
            {ROLE_SLUGS.map((slug) => (
              <MenuLink key={slug} href={`/for/${slug}`} current={here(`/for/${slug}`)}>
                {c.roles[slug].short}
              </MenuLink>
            ))}
          </MenuGroup>
          <MenuGroup title={c.nav.more}>
            <MenuLink href="/try" current={here("/try")}>
              {c.nav.try}
            </MenuLink>
            {links.map(([href, label]) => (
              <MenuLink key={href} href={href} current={here(href)}>
                {label}
              </MenuLink>
            ))}
            <div className="flex flex-wrap items-center gap-2 px-3 pt-3">
              <LanguageSwitch tone="night" className="sm:hidden" />
              <span className="md:hidden">
                <CreateWorkspaceButton size="md" />
              </span>
            </div>
          </MenuGroup>
        </div>
      </nav>
    </header>
  );
}

function MenuGroup({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-0.5">
      <p className="px-3 pb-1 font-mono text-[11.5px] uppercase tracking-[0.12em] text-night-faint">{title}</p>
      {children}
    </div>
  );
}

function MenuLink({ href, current, children }: { href: string; current: boolean; children: ReactNode }) {
  return (
    <Link href={href} aria-current={current ? "page" : undefined} className="rounded-lg px-3 py-2.5 text-[15px] text-[#e6edf7] hover:bg-[rgba(148,163,184,0.12)] aria-[current=page]:bg-[rgba(148,163,184,0.12)]">
      {children}
    </Link>
  );
}
