import type { ReactNode } from "react";
import type { Metadata } from "next";
import { serverLocale } from "@/lib/i18n-server";
import { SiteHeader } from "@/components/marketing/SiteHeader";
import { CloseBand, SiteFooter } from "@/components/marketing/SiteFooter";
import { RevealOnScroll } from "@/components/marketing/RevealOnScroll";
import { SITE_ORIGIN } from "@/lib/marketing/site";
import "./marketing.css";

/* The public site (DESIGN.md §10): every page shares the night header, the
 * close band and the footer. It uses the app's design tokens; fonts come
 * from the root layout, colours from `globals.css`. `.mkt` scopes the
 * entrance motion (marketing.css). */

const META = {
  en: {
    title: "IO Driven — your sensors report, your rules decide, your equipment responds",
    description:
      "Monitoring and automation for real equipment: IO Driven checks every sensor reading the moment it arrives and reacts in under two seconds, switching fans, pumps and valves or sending alerts.",
  },
  es: {
    title: "IO Driven — sensores que reportan, reglas que deciden, equipos que responden",
    description:
      "Monitoreo y automatización para equipos reales: IO Driven revisa cada lectura en cuanto llega y reacciona en menos de dos segundos, accionando ventiladores, bombas y válvulas o enviando alertas.",
  },
};

export async function generateMetadata(): Promise<Metadata> {
  // Each page sets its own title, description and canonical path.
  return { ...META[await serverLocale()], metadataBase: new URL(SITE_ORIGIN), alternates: { canonical: "/" } };
}

export default async function MarketingLayout({ children }: { children: ReactNode }) {
  const locale = await serverLocale();
  return (
    <div className="mkt">
      <SiteHeader />
      <main id="main">{children}</main>
      <CloseBand locale={locale} />
      <SiteFooter locale={locale} />
      <RevealOnScroll />
    </div>
  );
}
