import type { Metadata } from "next";
import { serverLocale } from "@/lib/i18n-server";
import { cn } from "@/lib/cn";
import { hardwareCopy } from "@/lib/marketing/copy/hardware";
import { CreateWorkspaceButton } from "@/components/marketing/CreateWorkspaceButton";
import { TalkToUsButton } from "@/components/marketing/TalkToUsButton";
import { INNER, PageHead } from "@/components/marketing/ui";
import { buttonClassName } from "@/components/ui/Button";

export async function generateMetadata(): Promise<Metadata> {
  const c = hardwareCopy(await serverLocale()).deployment;
  return { title: c.metaTitle, description: c.lead, alternates: { canonical: "/deployment" } };
}

/** Deployment (DESIGN.md §10): shared cloud, dedicated cloud and on-premise
 * compared. No prices or plan tiers until billing is real. */
export default async function DeploymentPage() {
  const c = hardwareCopy(await serverLocale()).deployment;
  return (
    <>
      <PageHead eyebrow={c.eyebrow} title={c.title} lead={c.lead} />
      <div className={cn(INNER, "pb-24 pt-10")}>
        {/* Phones: one card per option instead of a table to scroll sideways. */}
        <div className="grid gap-4 md:hidden">
          {c.cols.map(([name, sub], i) => (
            <section key={name} className="rounded-2xl border border-border bg-surface p-5 shadow-card">
              <h2 className="text-[17px] font-semibold text-ink">{name}</h2>
              <p className="text-[13px] text-ink-muted">{sub}</p>
              <dl className="mt-3 grid gap-2.5 text-[14.5px]">
                {c.rows.map(([label, ...cells]) => (
                  <div key={label}>
                    <dt className="text-[13px] text-ink-muted">{label}</dt>
                    <dd className="text-ink">{cells[i]}</dd>
                  </div>
                ))}
              </dl>
            </section>
          ))}
        </div>
        <div className="hidden overflow-x-auto rounded-2xl border border-border bg-surface shadow-card md:block">
          <table className="w-full border-collapse text-left text-[14.5px]">
            <caption className="sr-only">{c.caption}</caption>
            <thead>
              <tr>
                <td className="w-[22%] border-b border-border p-4" />
                {c.cols.map(([name, sub]) => (
                  <th key={name} scope="col" className="border-b border-border p-4 align-bottom">
                    <span className="block text-[16px] font-semibold text-ink">{name}</span>
                    <span className="block text-[13px] font-normal text-ink-muted">{sub}</span>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {c.rows.map(([label, ...cells]) => (
                <tr key={label} className="border-b border-border-soft last:border-b-0">
                  <th scope="row" className="p-4 align-top font-medium text-ink-muted">
                    {label}
                  </th>
                  {cells.map((cell, i) => (
                    <td key={i} className="p-4 align-top text-ink">
                      {cell}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-4 max-w-[70ch] text-[14.5px] text-ink-muted">{c.note}</p>
        <div className="mt-6 flex flex-wrap gap-2.5">
          <CreateWorkspaceButton tone="light" />
          <TalkToUsButton className={buttonClassName({ variant: "secondary" })}>{c.talk}</TalkToUsButton>
        </div>
      </div>
    </>
  );
}
