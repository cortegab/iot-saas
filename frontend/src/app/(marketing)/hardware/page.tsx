import type { Metadata } from "next";
import { serverLocale } from "@/lib/i18n-server";
import { cn } from "@/lib/cn";
import { hardwareCopy } from "@/lib/marketing/copy/hardware";
import { industriesCopy, type Status } from "@/lib/marketing/copy/industries";
import { StatusChip } from "@/components/marketing/StatusChip";
import { INNER, PageHead } from "@/components/marketing/ui";

export async function generateMetadata(): Promise<Metadata> {
  const c = hardwareCopy(await serverLocale()).hardware;
  return { title: c.metaTitle, description: c.lead, alternates: { canonical: "/hardware" } };
}

/** Devices and integrations (DESIGN.md §10): grouped by how much the visitor
 * does themselves, each with its SCOPE.md status. */
export default async function HardwarePage() {
  const locale = await serverLocale();
  const c = hardwareCopy(locale).hardware;
  const words = industriesCopy(locale).status;
  return (
    <>
      <PageHead eyebrow={c.eyebrow} title={c.title} lead={c.lead}>
        <dl aria-label={c.legend} className="mt-6 flex flex-wrap gap-x-6 gap-y-2 text-[13.5px] text-ink-muted">
          {(["native", "contract", "planned"] as Status[]).map((s) => (
            <div key={s} className="flex items-center gap-2">
              <dt>
                <StatusChip status={s} label={words[s]} />
              </dt>
              <dd>{c.legendItems[s]}</dd>
            </div>
          ))}
        </dl>
      </PageHead>
      <div className={cn(INNER, "grid gap-5 pb-24 pt-10 md:grid-cols-2")}>
        {c.groups.map((g) => (
          <section key={g.title} data-reveal className="rounded-2xl border border-border bg-surface p-5 shadow-card">
            <h2 className="text-[19px] font-semibold tracking-[-0.01em] text-ink">{g.title}</h2>
            <p className="mt-1.5 text-[14.5px] text-ink-muted">{g.plain}</p>
            <ul className="mt-4 border-t border-border">
              {g.items.map(([name, status, detail]) => (
                <li key={name} className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-4 gap-y-1 border-b border-border-soft py-3 last:border-b-0">
                  <span className="text-ink">{name}</span>
                  <StatusChip status={status} label={words[status]} />
                  {detail && <small className="text-[13.5px] text-ink-muted">{detail}</small>}
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </>
  );
}
