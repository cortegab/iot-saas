"use client";

import Image from "next/image";
import { useCallback, useEffect, useMemo, useReducer, useRef, useState } from "react";
import { formatNumber } from "@iodriven/shared/i18n";
import { Button } from "@/components/ui/Button";
import { SegmentedControl } from "@/components/ui/SegmentedControl";
import { cn } from "@/lib/cn";
import { useLocale } from "@/lib/i18n";
import { simCopy } from "@/lib/marketing/copy/sim";
import { PHOTOS, type PhotoKey } from "@/lib/marketing/photos";
import {
  HISTORY, SCENARIO_KEYS, canSwitchByHand, createSim, ruleStatus, setDrive, setMode, setOn, setQuiet, setReset, startEvent,
  switchByHand, tick, why, type ScenarioKey, type SimState,
} from "@/lib/marketing/rule-sim";

/* The public site's rule simulation (DESIGN.md §10): on /try with a tab per
 * situation, and on each industry page with its own situation. Runs in the
 * browser and says so; the engine is rule-sim.ts. One simulated second every
 * 0.7 s; paused under reduced motion until the visitor presses Resume. */

const TICK_MS = 700;
const TAB_PHOTOS: Record<ScenarioKey, PhotoKey> = { greenhouse: "greenhouse-wide", tank: "pumps", coldroom: "cold-room-inside", line: "machines" };

function OutputIcon({ kind, on }: { kind: ScenarioKey; on: boolean }) {
  if (kind === "coldroom") {
    return (
      <svg viewBox="0 0 24 24" aria-hidden className={cn("h-12 w-12 fill-none stroke-[1.8]", on ? "stroke-status-offline motion-safe:animate-pulse" : "stroke-ink-muted")}>
        <path d="M6 16V11a6 6 0 1 1 12 0v5l2 2H4z" strokeLinejoin="round" />
        <path d="M10 20a2 2 0 0 0 4 0" />
      </svg>
    );
  }
  const blades =
    kind === "greenhouse"
      ? [0, 120, 240].map((a) => <path key={a} transform={`rotate(${a})`} d="M0 0 C7 -7 7 -20 0 -24 C-7 -20 -7 -7 0 0Z" />)
      : kind === "tank"
        ? [0, 90, 180, 270].map((a) => <path key={a} transform={`rotate(${a})`} d="M0 0 L5 -22 L-5 -22Z" />)
        : [
            <path key="ring" fillRule="evenodd" d="M0 -15A15 15 0 1 1 0 15A15 15 0 1 1 0 -15ZM0 -6A6 6 0 1 0 0 6A6 6 0 1 0 0 -6Z" />,
            ...[0, 45, 90, 135, 180, 225, 270, 315].map((a) => <path key={a} transform={`rotate(${a})`} d="M-3.5 -21h7v8h-7z" />),
          ];
  return (
    <svg viewBox="-30 -30 60 60" aria-hidden className="h-12 w-12">
      <circle r="27" className="fill-surface stroke-border" />
      <g className={cn(on ? "fill-accent motion-safe:animate-[spin_0.9s_linear_infinite]" : "fill-ink-muted")}>{blades}</g>
      {kind !== "line" && <circle r="4" className="fill-ink" />}
    </svg>
  );
}

export function RuleSandbox({ initial, tabs = false, className }: { initial: ScenarioKey; tabs?: boolean; className?: string }) {
  const locale = useLocale();
  const c = simCopy(locale);
  const st = useRef<SimState>(createSim(initial));
  const [, render] = useReducer((n: number) => n + 1, 0);
  const [paused, setPaused] = useState(false);

  const load = useCallback((key: ScenarioKey) => {
    st.current = createSim(key);
    render();
  }, []);

  // A new situation from the page (an industry link, ?scenario=).
  useEffect(() => load(initial), [initial, load]);

  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) setPaused(true);
  }, []);

  useEffect(() => {
    if (paused) return;
    const id = setInterval(() => {
      tick(st.current);
      render();
    }, TICK_MS);
    return () => clearInterval(id);
  }, [paused]);

  const s = st.current;
  const sc = s.sc;
  const w = c.scenarios[sc.key];
  const fmt = useMemo(
    () => (v: number) => `${formatNumber(locale, v, { minimumFractionDigits: sc.decimals, maximumFractionDigits: sc.decimals })} ${sc.unit}`,
    [locale, sc.decimals, sc.unit],
  );
  const act = (f: () => void) => () => {
    f();
    render();
  };

  const status = ruleStatus(s);
  const statusTone = { unknown: "text-status-unknown", fired: "text-accent", waiting: "text-status-pending", holding: "text-status-pending", armed: "text-status-online" }[status.kind];
  const statusSub =
    status.kind === "unknown" ? c.status.unknown[1]
    : status.kind === "fired" ? c.status.fired[1](sc.dir, fmt(s.reset))
    : status.kind === "waiting" ? c.status.waiting[1](status.left)
    : status.kind === "holding" ? c.status.holding[1](status.held, s.hold)
    : c.status.armed[1](sc.dir, fmt(s.on));
  const outActive = s.out;

  // Chart: the last 90 readings against the turn-on and reset levels.
  const [lo, hi] = sc.view;
  const W = 600, H = 170;
  const Y = (v: number) => 10 + (1 - (Math.min(hi, Math.max(lo, v)) - lo) / (hi - lo)) * (H - 20);
  const X = (i: number) => (i / (HISTORY - 1)) * W;
  let d = "", pen = false;
  const off = HISTORY - s.hist.length;
  s.hist.forEach((v, i) => {
    if (v == null) {
      pen = false;
      return;
    }
    d += `${pen ? "L" : "M"}${X(i + off).toFixed(1)} ${Y(v).toFixed(1)} `;
    pen = true;
  });

  const whyText = c.why(why(s), { w, dir: sc.dir, on: fmt(s.on), reset: fmt(s.reset), now: s.v == null ? "—" : fmt(s.v), hold: s.hold, out: s.out, ago: s.t - s.last });
  const clock = (t: number) => {
    const x = 8 * 3600 + 13 * 60 + t;
    return [Math.floor(x / 3600), Math.floor(x / 60) % 60, x % 60].map((n) => String(n).padStart(2, "0")).join(":");
  };
  const range = (value: number, onChange: (v: number) => void, label: string, min = sc.min, max = sc.max, step = sc.step) => (
    <label className="grid gap-1.5 text-[13.5px] text-ink">
      <span>{label}</span>
      <input type="range" min={min} max={max} step={step} value={value} onChange={(e) => onChange(+e.target.value)} className="w-full accent-[var(--color-accent)]" />
    </label>
  );

  return (
    <div className={cn("grid gap-4", className)}>
      <p className="flex flex-wrap items-center gap-1.5 rounded-xl border border-status-pending/30 bg-status-pending-surface px-3.5 py-2.5 text-sm text-ink">
        <span aria-hidden className="h-2 w-2 rounded-full bg-status-pending" />
        <b className="font-semibold">{c.banner[0]}</b> {c.banner[1]}
      </p>

      {tabs && (
        <div role="tablist" aria-label={c.tabs} className="flex flex-wrap gap-2.5">
          {SCENARIO_KEYS.map((k) => (
            <button
              key={k}
              type="button"
              role="tab"
              aria-selected={k === sc.key}
              data-scenario={k}
              onClick={() => {
                load(k);
                const url = new URL(window.location.href);
                url.searchParams.set("scenario", k);
                window.history.replaceState(null, "", url);
              }}
              className={cn(
                "flex items-center gap-2.5 rounded-xl border bg-surface py-1.5 pl-1.5 pr-3.5 text-sm font-medium text-ink",
                k === sc.key ? "border-accent ring-1 ring-accent" : "border-border hover:border-ink-muted/50",
              )}
            >
              <Image src={PHOTOS[TAB_PHOTOS[k]].src} alt="" width={44} height={34} className="h-[34px] w-11 rounded-lg object-cover" />
              {c.scenarios[k].title}
            </button>
          ))}
        </div>
      )}

      <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div className="rounded-2xl border border-border bg-surface p-5 shadow-card">
          <div className="grid gap-3 sm:grid-cols-3">
            <div className="rounded-xl border border-border-soft bg-canvas p-3.5">
              <p className="text-[12.5px] text-ink-muted">{w.metric}</p>
              <p className="mt-1 font-mono text-[26px] tracking-[-0.02em] text-ink tabular-nums">{s.v == null ? "—" : fmt(s.v)}</p>
              <p className="mt-1 flex items-center gap-1.5 text-[12.5px] text-ink-muted">
                <span aria-hidden className={cn("h-2 w-2 rounded-full", s.quiet ? "bg-status-unknown" : "bg-status-online")} />
                {s.quiet ? c.noReading : c.reporting}
              </p>
            </div>
            <div className="rounded-xl border border-border-soft bg-canvas p-3.5" aria-live="polite">
              <p className="text-[12.5px] text-ink-muted">{c.rule}</p>
              <p className={cn("mt-1.5 flex items-center gap-1.5 text-[17px] font-semibold", statusTone)}>
                <span aria-hidden className="h-2 w-2 rounded-full bg-current" />
                {c.status[status.kind][0]}
              </p>
              <p className="mt-1 text-[12.5px] text-ink-muted">{statusSub}</p>
            </div>
            <div className={cn("flex items-center gap-3 rounded-xl border p-3.5", outActive ? "border-accent/50 bg-accent-muted" : "border-border-soft bg-canvas")}>
              <OutputIcon kind={sc.key} on={s.out} />
              <div>
                <p className="text-[12.5px] text-ink-muted">{w.out}</p>
                <p className="text-[17px] font-semibold text-ink">
                  {w.state[+s.out]}
                  {s.mode === "manual" && <span className="font-normal text-ink-muted"> · {c.manualSuffix}</span>}
                </p>
              </div>
            </div>
          </div>

          <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={c.chart} className="mt-4 block h-auto w-full overflow-visible">
            <line x1="0" x2={W} y1={Y(s.on)} y2={Y(s.on)} className="stroke-status-offline" strokeDasharray="4 4" />
            <text x={W - 6} y={Y(s.on) - 5} textAnchor="end" className="fill-ink-muted font-mono text-[11px]">
              {c.onLine(sc.dir)} {fmt(s.on)}
            </text>
            <line x1="0" x2={W} y1={Y(s.reset)} y2={Y(s.reset)} className="stroke-status-online" strokeDasharray="4 4" />
            <text x={W - 6} y={Y(s.reset) + (sc.dir === "above" ? 14 : -5)} textAnchor="end" className="fill-ink-muted font-mono text-[11px]">
              {c.resetLine} {fmt(s.reset)}
            </text>
            <path d={d} fill="none" className="stroke-chart" strokeWidth="2.2" strokeLinejoin="round" />
          </svg>

          <p className="mt-3.5 min-h-[70px] rounded-xl border-l-[3px] border-accent bg-canvas px-3.5 py-3 text-[14.5px] leading-relaxed text-ink">{whyText}</p>

          <h3 className="mb-2 mt-4 text-sm font-semibold text-ink">{c.history}</h3>
          <ol className="max-h-[236px] overflow-y-auto text-[13.5px]">
            {s.log.map((e, i) => (
              <li key={`${e.t}-${i}-${s.log.length}`} className="grid grid-cols-[70px_minmax(0,1fr)] gap-2.5 border-b border-border-soft py-1.5">
                <time className="font-mono text-[12.5px] text-ink-muted">{clock(e.t)}</time>
                <span className={cn(e.kind === "cmd" && "font-medium text-accent-strong", e.kind === "fire" && "font-medium", e.kind === "ok" && "text-ink")}>
                  {e.kind === "ok" && <span className="text-status-online">✓ </span>}
                  {c.log(e, w, sc.dir, fmt, fmt(s.on))}
                </span>
              </li>
            ))}
          </ol>
        </div>

        <div className="grid gap-[18px] rounded-2xl border border-border bg-surface p-5 shadow-card">
          <fieldset className="grid gap-3 border-b border-border-soft pb-[18px]">
            <legend className="mb-2.5 text-[14.5px] font-semibold text-ink">{c.reading}</legend>
            <SegmentedControl
              ariaLabel={c.reading}
              value={s.drive}
              onChange={(v) => act(() => setDrive(s, v))()}
              options={[{ value: "auto", label: c.letItRun }, { value: "hand", label: c.setIt }]}
            />
            <div className={cn(s.drive !== "hand" && "opacity-50")}>
              {range(s.hand, (v) => act(() => { setDrive(s, "hand"); s.hand = v; })(), `${w.metric} ${fmt(s.hand)}`)}
            </div>
            <div className="flex flex-wrap gap-2">
              <Button variant="secondary" size="sm" title={w.event[1]} onClick={act(() => startEvent(s))}>
                {w.event[0]}
              </Button>
              <Button variant="secondary" size="sm" onClick={act(() => setQuiet(s, !s.quiet))}>
                {s.quiet ? c.reports : c.quiet}
              </Button>
            </div>
          </fieldset>

          <fieldset className="grid gap-3 border-b border-border-soft pb-[18px]">
            <legend className="mb-2.5 text-[14.5px] font-semibold text-ink">{c.theRule}</legend>
            <p className="rounded-lg bg-canvas px-3 py-2.5 text-sm leading-relaxed text-ink">{c.sentence(w, sc.dir, fmt(s.on), s.hold, fmt(s.reset))}</p>
            {range(s.on, (v) => act(() => setOn(s, v))(), `${c.turnsOn} ${fmt(s.on)}`)}
            {range(s.reset, (v) => act(() => setReset(s, v))(), `${c.resets} ${fmt(s.reset)}`)}
            {range(s.hold, (v) => act(() => { s.hold = v; })(), `${c.hold} ${c.seconds(s.hold)}`, 0, 15, 1)}
            {range(s.interval, (v) => act(() => { s.interval = v; })(), `${c.interval} ${c.seconds(s.interval)}`, 0, 60, 5)}
          </fieldset>

          <fieldset className="grid gap-3 border-b border-border-soft pb-[18px]">
            <legend className="mb-2.5 text-[14.5px] font-semibold text-ink">{w.out}</legend>
            <SegmentedControl
              ariaLabel={w.out}
              value={s.mode}
              onChange={(v) => act(() => setMode(s, v))()}
              options={[{ value: "auto", label: c.automatic }, { value: "manual", label: c.manual }]}
            />
            {canSwitchByHand(s) && (
              <Button variant="secondary" size="sm" className="justify-self-start" onClick={act(() => switchByHand(s))}>
                {w.toggle[+!s.out]}
              </Button>
            )}
          </fieldset>

          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" size="sm" onClick={() => setPaused((p) => !p)}>
              {paused ? c.resume : c.pause}
            </Button>
            <Button variant="secondary" size="sm" onClick={() => load(sc.key)}>
              {c.restart}
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}
