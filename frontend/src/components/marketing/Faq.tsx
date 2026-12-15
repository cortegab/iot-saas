import { ChevronDown } from "lucide-react";

/** Questions and answers on the public pages: one folded row each. */
export function Faq({ items, firstOpen = false }: { items: [string, string][]; firstOpen?: boolean }) {
  return (
    <div className="flex flex-col border-t border-border">
      {items.map(([q, a], i) => (
        <details key={q} open={firstOpen && i === 0} className="group border-b border-border">
          <summary className="flex cursor-pointer list-none justify-between gap-3 py-[18px] text-[16px] font-semibold text-ink [&::-webkit-details-marker]:hidden">
            {q}
            <ChevronDown aria-hidden size={16} className="mt-[3px] shrink-0 text-ink-muted transition-transform group-open:rotate-180" />
          </summary>
          <div className="max-w-[64ch] pb-[18px] leading-[1.65] text-ink-muted">{a}</div>
        </details>
      ))}
    </div>
  );
}
