"use client";

import { useEffect, useState } from "react";
import { cn } from "@/lib/cn";
import { useLocale } from "@/lib/i18n";
import { howCopy } from "@/lib/marketing/copy/how";

/* How it works as one connected sequence (DESIGN.md §10): Sense · Decide ·
 * Act · Confirm, following one greenhouse fan. It advances every 2.2 s
 * until the visitor picks a step; under reduced motion it stays on the
 * first. Each step folds its technical details. Vertical below md. */

const STEP_MS = 2200;

function Visual({ step }: { step: number }) {
  const v = howCopy(useLocale()).visuals;
  const chip = "inline-flex items-center gap-1.5 rounded-full border border-border bg-surface px-3 py-1.5 text-[13px] text-ink";
  const dot = <span aria-hidden className="h-2 w-2 rounded-full bg-status-online" />;
  if (step === 0)
    return (
      <span className={chip}>
        {dot}
        {v.sense[0]} · <b className="font-mono font-medium tabular-nums">{v.sense[1]}</b>
      </span>
    );
  if (step === 1)
    return (
      <span className="inline-flex items-center gap-1 rounded-lg bg-canvas px-3 py-1.5 font-mono text-[12.5px] text-ink-muted">
        {v.decide[0]} <b className="text-ink">{v.decide[1]}</b> {v.decide[2]} <b className="text-ink">{v.decide[3]}</b> <span className="text-status-online">✓</span>
      </span>
    );
  if (step === 2)
    return (
      <span className={cn(chip, "border-accent/40 bg-accent-muted text-accent-strong")}>
        {v.act[0]} <b className="font-semibold">{v.act[1]}</b>
      </span>
    );
  return (
    <span className={chip}>
      {dot}
      {v.confirm[0]} · <span className="font-mono tabular-nums">{v.confirm[1]}</span>
    </span>
  );
}

export function Journey({ withDetails = true }: { withDetails?: boolean }) {
  const c = howCopy(useLocale());
  const [active, setActive] = useState(0);
  const [auto, setAuto] = useState(true);

  useEffect(() => {
    if (!auto || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const id = setInterval(() => setActive((i) => (i + 1) % c.steps.length), STEP_MS);
    return () => clearInterval(id);
  }, [auto, c.steps.length]);

  const progress = `${(active / (c.steps.length - 1)) * 100}%`;
  return (
    <div className="relative">
      {/* The track behind the numbers: horizontal from md, vertical below. */}
      <div aria-hidden className="absolute bottom-[18px] left-[17px] top-[18px] w-0.5 bg-border md:bottom-auto md:left-[12.5%] md:right-[12.5%] md:top-[17px] md:h-0.5 md:w-auto">
        <div className="absolute left-0 top-0 h-[var(--p)] w-full bg-accent transition-all duration-500 md:h-full md:w-[var(--p)]" style={{ ["--p" as string]: progress }} />
      </div>
      <ol className="relative grid gap-6 md:grid-cols-4 md:gap-4">
        {c.steps.map(([name, body, tech], i) => {
          const on = i === active;
          const done = i < active;
          return (
            <li key={name} className="grid grid-cols-[36px_minmax(0,1fr)] gap-x-3.5 gap-y-2.5 md:flex md:flex-col md:items-center md:text-center">
              <button
                type="button"
                aria-pressed={on}
                aria-label={c.stepLabel(i + 1, name)}
                onClick={() => {
                  setAuto(false);
                  setActive(i);
                }}
                className={cn(
                  "row-span-4 grid h-9 w-9 place-items-center rounded-full border-2 font-mono text-sm font-semibold transition-colors",
                  on ? "border-accent bg-accent text-on-accent" : done ? "border-accent bg-surface text-accent" : "border-border bg-surface text-ink-muted",
                )}
              >
                {i + 1}
              </button>
              <p className="text-[17px] font-semibold text-ink">{name}</p>
              <div className={cn("min-h-[36px] transition-all duration-300 md:grid md:place-items-center", on ? "opacity-100" : "scale-[0.97] opacity-45")}>
                <Visual step={i} />
              </div>
              <p className="text-[14.5px] leading-relaxed text-ink-muted">{body}</p>
              {withDetails && (
                <details className="group col-start-2 w-full border-t border-dashed border-border pt-2.5 text-left md:mt-auto">
                  <summary className="cursor-pointer list-none font-mono text-[12.5px] font-medium text-accent [&::-webkit-details-marker]:hidden">
                    <span aria-hidden className="group-open:hidden">{"+ "}</span>
                    <span aria-hidden className="hidden group-open:inline">{"– "}</span>
                    {c.techLabel}
                  </summary>
                  <p className="mt-2 text-[13.5px] leading-relaxed text-ink-muted">{tech}</p>
                </details>
              )}
            </li>
          );
        })}
      </ol>
      <p className="mt-6 text-center text-[13.5px] text-ink-muted">{c.foot}</p>
    </div>
  );
}
