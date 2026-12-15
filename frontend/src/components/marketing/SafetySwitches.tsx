"use client";

import { useId, useState } from "react";
import { Switch } from "@/components/ui/Switch";
import { cn } from "@/lib/cn";
import { useLocale } from "@/lib/i18n";
import { howCopy } from "@/lib/marketing/copy/how";
import { SAFETY_N, SAFETY_ON, SAFETY_RESET, SAFETY_SERIES, simulateSafety, type Safeguards } from "@/lib/marketing/safety-sim";

/* The safeguards on one noisy reading (DESIGN.md §10): switch hold time,
 * hysteresis and minimum interval on and off, and watch when the fan would
 * run and how often it switches (all off: 24; all on: 2). */

const W = 600, H = 190;
const y = (v: number) => H - 34 - ((v - 24) / 10) * (H - 50);
const x = (i: number) => (i / (SAFETY_N - 1)) * W;
const PATH = SAFETY_SERIES.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(v).toFixed(1)}`).join(" ");

export function SafetySwitches() {
  const c = howCopy(useLocale()).safety;
  const [on, setOn] = useState<Safeguards>({ hold: true, hysteresis: true, interval: true });
  const ids = [useId(), useId(), useId()];
  const { spans, switches } = simulateSafety(on);
  const cycles = Math.ceil(switches / 2);
  const all = on.hold && on.hysteresis && on.interval;
  const none = !on.hold && !on.hysteresis && !on.interval;
  const keys: (keyof Safeguards)[] = ["hold", "hysteresis", "interval"];

  return (
    <div className="rounded-2xl border border-border bg-surface p-5 shadow-card">
      <div role="group" aria-label={c.switchesLabel} className="grid gap-3 md:grid-cols-3">
        {keys.map((k, i) => (
          <div key={k} className={cn("flex items-start gap-3 rounded-xl border p-3.5", on[k] ? "border-accent/40 bg-accent-muted" : "border-border bg-canvas")}>
            <Switch checked={on[k]} onChange={(v) => setOn((o) => ({ ...o, [k]: v }))} ariaLabelledBy={ids[i]} className="mt-0.5" />
            <span id={ids[i]} className="text-sm">
              <b className="block font-semibold text-ink">{c.cards[i][0]}</b>
              <small className="text-[13px] text-ink-muted">{c.switchDetails[i]}</small>
            </span>
          </div>
        ))}
      </div>

      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={c.chart} className="mt-5 block h-auto w-full overflow-visible">
        {spans.map(([a, b]) => (
          <rect key={`s${a}`} x={x(a)} y={8} width={Math.max(2, x(b) - x(a))} height={H - 42} rx={4} className="fill-accent/10" />
        ))}
        <line x1={0} x2={W} y1={y(SAFETY_ON)} y2={y(SAFETY_ON)} className="stroke-status-offline" strokeDasharray="4 4" />
        <text x={W - 6} y={y(SAFETY_ON) - 6} textAnchor="end" className="fill-ink-muted font-mono text-[11px]">
          {c.onLine}
        </text>
        {on.hysteresis && (
          <>
            <line x1={0} x2={W} y1={y(SAFETY_RESET)} y2={y(SAFETY_RESET)} className="stroke-status-online" strokeDasharray="4 4" />
            <text x={W - 6} y={y(SAFETY_RESET) + 15} textAnchor="end" className="fill-ink-muted font-mono text-[11px]">
              {c.resetLine}
            </text>
          </>
        )}
        <path d={PATH} fill="none" className="stroke-chart" strokeWidth={2.2} strokeLinejoin="round" />
        {spans.map(([a, b]) => (
          <rect key={`b${a}`} x={x(a)} y={H - 22} width={Math.max(2, x(b) - x(a))} height={12} rx={3} className="fill-accent" />
        ))}
        <text x={0} y={H - 26} className="fill-ink-muted font-mono text-[11px]">
          {c.fanRow}
        </text>
      </svg>

      <p aria-live="polite" className="mt-3 text-[15px] text-ink">
        <b className="font-mono tabular-nums">{c.count(switches)}</b> · {c.cycles(cycles)} {c.in10}.{" "}
        <span className={cn(none ? "text-status-offline" : all ? "text-status-online" : "text-status-pending")}>{none ? c.verdict.none : all ? c.verdict.all : c.verdict.some}</span>
      </p>
      <p className="mt-2.5 flex gap-2 text-[13.5px] text-status-unknown">
        <span aria-hidden className="mt-[7px] h-2 w-2 shrink-0 rounded-full bg-current" />
        {c.unknown}
      </p>
    </div>
  );
}
