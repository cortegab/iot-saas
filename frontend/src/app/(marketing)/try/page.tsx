import type { Metadata } from "next";
import { serverLocale } from "@/lib/i18n-server";
import { tryCopy } from "@/lib/marketing/copy/try";
import { SCENARIO_KEYS, type ScenarioKey } from "@/lib/marketing/rule-sim";
import { RuleSandbox } from "@/components/marketing/RuleSandbox";
import { INNER, PageHead } from "@/components/marketing/ui";

export async function generateMetadata(): Promise<Metadata> {
  const c = tryCopy(await serverLocale());
  return { title: c.metaTitle, description: c.metaDescription, alternates: { canonical: "/try" } };
}

/** Try it (DESIGN.md §10): the rule simulation with a tab per situation;
 * `?scenario=` opens one (industry pages link here). */
export default async function TryPage({ searchParams }: { searchParams: Promise<{ scenario?: string }> }) {
  const c = tryCopy(await serverLocale());
  const asked = (await searchParams).scenario;
  const initial: ScenarioKey = SCENARIO_KEYS.includes(asked as ScenarioKey) ? (asked as ScenarioKey) : "greenhouse";
  return (
    <>
      <PageHead eyebrow={c.eyebrow} title={c.title} lead={c.lead} />
      <div className={`${INNER} pb-24 pt-8`}>
        <RuleSandbox initial={initial} tabs />
      </div>
    </>
  );
}
