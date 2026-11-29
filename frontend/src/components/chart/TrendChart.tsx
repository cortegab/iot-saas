"use client";

import { useEffect, useRef, useState } from "react";
import uPlot from "uplot";
import "uplot/dist/uPlot.min.css";
import useSWR from "swr";
import { useApi } from "@/hooks/useApi";
import { ErrorState } from "@/components/ui/ErrorState";
import { LoadingSkeleton } from "@/components/ui/LoadingSkeleton";
import { ApiRequestError } from "@/lib/api-client";
import { boolBuckets } from "@/lib/bool-series";
import { SegmentedControl } from "@/components/ui/SegmentedControl";
import { DEFAULT_RANGE_MS, HOUR, RANGE_OPTIONS, pinnedWindow, resolutionFor, slideIntervalMs, type Resolution } from "@/lib/chart-range";
import { decimateMinMax } from "@/lib/chart-decimate";
import { axisIncrs, axisLabels } from "@/lib/chart-axis";
import { appendToWindow, liveBuffer, reseed, type Series } from "@/lib/live-buffer";
import { formatReading, isBoolMetric } from "@/lib/format-reading";
import type { components } from "@/types/api";
import { tActive as tr } from "@iodriven/shared/i18n";

type TelemetryDataResponse = components["schemas"]["TelemetryDataResponse"];
type CatalogMetric = components["schemas"]["CatalogMetric"];
// Every preset here ends at "now", so every fetch is inherently a live-window
// fetch — polling is always appropriate. A fixed-in-the-past custom range
// (not built in this pass) would need refreshInterval disabled instead
// (UX_UI_Description.md §4: don't re-fetch a historical range that can't change).

const RESOLUTION_LABEL: Record<Resolution, string | null> = {
  raw: null,
  get "1m"() { return tr("chart.avg1m"); },
  get "1h"() { return tr("chart.avg1h"); },
};

// An on/off metric's rollup average is the share of its *readings* that were
// On — not of the time (a pulse publishes an On and an Off together, which
// averages to 50% though it was Off almost all minute). What the rollup can
// say honestly is whether it was On at any point in the bucket (avg > 0), so
// aggregated ranges keep the same Off/On axis as raw ones (lib/bool-series).
const BOOL_RESOLUTION_LABEL: Record<Resolution, string | null> = {
  raw: null,
  get "1m"() { return tr("chart.bool1m"); },
  get "1h"() { return tr("chart.bool1h"); },
};

// On/off metrics hold their state until the next reading, so they're drawn
// as steps, never as ramps between readings.
const stepped = uPlot.paths.stepped?.({ align: 1 });

export interface ChartThreshold {
  value: number;
  label: string;
}

// The default must be one stable array: `thresholds` rebuilds the plot, and a
// fresh `[]` per render rebuilt every dashboard chart on every device update.
const NO_THRESHOLDS: ChartThreshold[] = [];

/** Reads a CSS custom property's resolved value so canvas drawing (which
 * cannot resolve var(...) itself) stays in sync with the active theme —
 * light is the default, `.dark` on <html> is the full peer theme
 * (globals.css) — without hard-coding either palette here. */
function useThemeColors() {
  const [colors, setColors] = useState({
    ink: "",
    inkMuted: "",
    border: "",
    chart: "",
    threshold: "",
    mono: "",
  });

  useEffect(() => {
    const read = () => {
      const style = getComputedStyle(document.documentElement);
      setColors({
        ink: style.getPropertyValue("--color-ink").trim(),
        inkMuted: style.getPropertyValue("--color-ink-muted").trim(),
        border: style.getPropertyValue("--color-border").trim(),
        // The series is the instrument colour; the threshold marker is the alert
        // colour, so a breached level stays legible against the trace.
        chart: style.getPropertyValue("--color-chart").trim(),
        threshold: style.getPropertyValue("--color-status-offline").trim(),
        // next/font's generated family list for Geist Mono.
        mono: style.getPropertyValue("--ff-mono").trim(),
      });
    };
    read();
    const observer = new MutationObserver(read);
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
    return () => observer.disconnect();
  }, []);

  return colors;
}

export function TrendChart({
  deviceId,
  metric,
  meta,
  thresholds = NO_THRESHOLDS,
  fillHeight = false,
  rangeMs: controlledRange,
}: {
  deviceId: string;
  metric: string;
  /** The metric's template entry: its name labels the series, and its type,
   * decimals and unit format the axis and legend. An on/off metric is drawn
   * as steps on an Off/On axis at every range, with no rule line —
   * the axis already says what the rule compares against. */
  meta?: CatalogMetric;
  thresholds?: ChartThreshold[];
  /** Default: a fixed 260px (140px for an on/off metric). When true, the
   * container fills its parent's height instead (dashboard widgets, where a
   * react-grid-layout cell already provides a real pixel height ancestor)
   * and the chart resizes with it via the ResizeObserver below. */
  fillHeight?: boolean;
  /** Set by the host (a dashboard's one range for every trend widget): the
   * chart then shows no range buttons of its own. */
  rangeMs?: number;
}) {
  const [ownRange, setRangeMs] = useState(DEFAULT_RANGE_MS);
  const rangeMs = controlledRange ?? ownRange;
  const rangeLabel = RANGE_OPTIONS.find((o) => o.ms === rangeMs)?.label ?? "";
  const resolution = resolutionFor(rangeMs);
  const colors = useThemeColors();
  const isBool = isBoolMetric(meta);
  // An on/off metric has two levels: half the height carries it (DESIGN.md
  // §5 Trend chart).
  const plotHeight = isBool ? 140 : 260;
  // Aggregated on/off data: On if any reading in the bucket was On.
  const anyOn = isBool && resolution !== "raw";

  // A stable cache key per (device, metric, window) — not a URL. `from` is
  // computed at fetch time instead of being baked into the key: a key that
  // re-anchored to "now" every few seconds minted a fresh cache entry each
  // time and froze the chart on the previous snapshot while it loaded. (Live
  // points no longer go through this key at all — see seriesRef below.)
  const encodedMetric = encodeURIComponent(metric);
  const queryKey = `/devices/${deviceId}/data?metric=${encodedMetric}&window=${rangeMs}&resolution=${resolution}`;

  // The reconciling backstop — live points come from lib/live-buffer (the
  // effect below), so the tip moves in real time; this periodic refetch just
  // resnaps to the authoritative series (and, on wider ranges, the bucket
  // averages).
  //
  // keepPreviousData: switching range or metric changes the key — without this
  // the chart would blank to a loading skeleton while the new key's first fetch runs.
  // The result is tagged with the series it was fetched for, because during a
  // metric switch `data` is still the *previous* metric's (see the seed effect).
  const seriesId = `${deviceId}|${metric}`;
  const api = useApi();
  const { data, error, isLoading } = useSWR<{ seriesId: string; response: TelemetryDataResponse }>(
    queryKey,
    async () => {
      const from = new Date(Date.now() - rangeMs).toISOString();
      const response = await api.get<TelemetryDataResponse>(
        `/devices/${deviceId}/data?metric=${encodedMetric}&from=${encodeURIComponent(from)}&resolution=${resolution}`,
      );
      return { seriesId, response };
    },
    {
      refreshInterval: rangeMs <= 6 * HOUR ? 20_000 : 60_000,
      keepPreviousData: true,
    },
  );

  const containerRef = useRef<HTMLDivElement>(null);
  const plotRef = useRef<uPlot | null>(null);
  // The x axis follows "now" until the user drag-zooms; double-click (or a
  // new range) resumes following. Refs, so the plot isn't rebuilt for either.
  const followRef = useRef(true);
  const rangeRef = useRef(rangeMs);
  rangeRef.current = rangeMs;

  const pinX = (u: uPlot) => {
    const [min, max] = pinnedWindow(rangeRef.current);
    u.setScale("x", { min, max });
  };

  // The drawn series, as uPlot's columns (x in epoch seconds), held outside
  // React: seeded once per fetch, then appended to in place by every live
  // flush. A device publishing 20×/s used to re-derive (and re-parse) the
  // whole window and re-render this component on every reading.
  const seriesRef = useRef<Series>({ id: seriesId, xs: [], ys: [] });
  const [hasPoints, setHasPoints] = useState(false);
  const bucketSec = resolution === "1h" ? 3600 : 60;
  const chartDataRef = useRef<() => uPlot.AlignedData>(() => [[], []]);
  chartDataRef.current = () => {
    const { xs, ys } = seriesRef.current;
    if (anyOn) return boolBuckets(xs, ys, bucketSec);
    // Following "now", the whole series spans the plot: keep min/max per
    // pixel column. A drag-zoom draws every point, so detail isn't lost.
    if (!followRef.current) return [xs, ys];
    return decimateMinMax(xs, ys, containerRef.current?.clientWidth ?? 0);
  };

  // Put the window back (pinned, or the user's zoom) without letting setData
  // re-fit the scales first — one paint per flush, not two. Setting x also
  // re-ranges y over what's visible.
  const redraw = () => {
    const u = plotRef.current;
    if (!u) return;
    const { min, max } = u.scales.x;
    u.setData(chartDataRef.current(), false);
    if (followRef.current || min == null || max == null) pinX(u);
    else u.setScale("x", { min, max });
  };
  const redrawRef = useRef(redraw);
  redrawRef.current = redraw;

  // A fetch (first load, the periodic refetch, a new range) reseeds the
  // series; live points newer than what the fetch returned (the DB lags by
  // its ~1s batch flush) are kept on the end. On a metric switch, `data` is
  // still the previous metric's until the new fetch lands: start this
  // series empty rather than draw — or append onto — the other one.
  useEffect(() => {
    if (!data || data.seriesId !== seriesId) {
      if (seriesRef.current.id !== seriesId) {
        seriesRef.current = { id: seriesId, xs: [], ys: [] };
        setHasPoints(false);
        redrawRef.current();
      }
      return;
    }
    const fetched = data.response.points;
    const xs = fetched.map((p) => Date.parse(p.time) / 1000);
    const ys = fetched.map((p) => p.value);
    seriesRef.current = reseed(seriesRef.current, seriesId, xs, ys);
    setHasPoints(seriesRef.current.xs.length > 0);
    redrawRef.current();
  }, [data, seriesId]);

  // Live points: one batch per buffer flush (at most 4×/s), straight into
  // the plot — no React render.
  useEffect(
    () =>
      liveBuffer.subscribeSeries(deviceId, metric, (batch) => {
        if (seriesRef.current.id !== seriesId) seriesRef.current = { id: seriesId, xs: [], ys: [] };
        const { xs, ys } = seriesRef.current;
        appendToWindow(xs, ys, batch, (Date.now() - rangeRef.current) / 1000);
        setHasPoints(xs.length > 0);
        redrawRef.current();
      }),
    [deviceId, metric, seriesId],
  );

  // Rebuild (not just re-set-data) whenever the theme or threshold set changes,
  // since axis/grid colors and the threshold-line draw hook are baked into the
  // uPlot options at construction time.
  useEffect(() => {
    if (!containerRef.current || !colors.ink) return;
    plotRef.current?.destroy();

    const drawThresholds: uPlot.Hooks.Defs["draw"] = (u) => {
      const { ctx } = u;
      ctx.save();
      ctx.font = `11px ${colors.mono ? `${colors.mono}, ` : ""}ui-monospace, monospace`;
      for (const t of thresholds) {
        const y = u.valToPos(t.value, "y", true);
        if (y < u.bbox.top || y > u.bbox.top + u.bbox.height) continue;
        ctx.strokeStyle = colors.threshold;
        ctx.setLineDash([4, 4]);
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(u.bbox.left, y);
        ctx.lineTo(u.bbox.left + u.bbox.width, y);
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.fillStyle = colors.threshold;
        ctx.textAlign = "right";
        ctx.fillText(t.label, u.bbox.left + u.bbox.width - 4, y - 4);
      }
      ctx.restore();
    };

    const axis = { stroke: colors.inkMuted, grid: { stroke: colors.border, width: 1 }, ticks: { stroke: colors.border } };
    const unit = meta?.unit ? ` ${meta.unit}` : "";
    const isHex = /^#[0-9a-f]{6}$/i.test(colors.chart);
    const legendValue = (_u: uPlot, v: number | null) =>
      v == null ? "--" : `${formatReading(v, meta)}${isBool ? "" : unit}`;

    const opts: uPlot.Options = {
      width: containerRef.current.clientWidth,
      height: fillHeight ? containerRef.current.clientHeight || 200 : plotHeight,
      padding: [16, 8, 0, 0],
      cursor: { drag: { x: true, y: false } },
      scales: {
        x: { time: true },
        ...(isBool && { y: { range: [-0.1, 1.1] } }),
      },
      axes: [
        axis,
        isBool
          ? { ...axis, splits: () => [0, 1], values: (_u, vs) => vs.map((v) => (v ? tr("chart.on") : tr("chart.off"))) }
          : {
              ...axis,
              // No gridline finer than the metric's decimals, and labels with
              // as many decimals as the step (lib/chart-axis).
              incrs: axisIncrs(meta?.decimals),
              values: (_u, splits, _axisIdx, _space, incr) => axisLabels(splits, incr),
            },
      ],
      series: [
        {},
        {
          label: meta?.name ?? metric,
          stroke: colors.chart,
          width: 2,
          value: legendValue,
          // (--color-chart is a #rrggbb token; canvas can't resolve color-mix,
          // so translucency is a hex alpha suffix.)
          ...(isBool
            ? {
                paths: stepped,
                fillTo: 0,
                // A light wash under the On periods, so they read at a glance.
                fill: isHex ? `${colors.chart}24` : undefined,
              }
            : {
                // A faint gradient under the line (DESIGN.md §5), fading to
                // nothing at the bottom of the plot. Built per draw: it spans
                // the plot box, which changes on resize.
                fillTo: (u: uPlot) => u.scales.y.min ?? 0,
                fill: isHex
                  ? (u: uPlot) => {
                      // uPlot also asks once while building, before the plot box is sized.
                      const { top, height } = u.bbox ?? {};
                      if (!Number.isFinite(top) || !Number.isFinite(height)) return `${colors.chart}1a`;
                      const g = u.ctx.createLinearGradient(0, top, 0, top + height);
                      g.addColorStop(0, `${colors.chart}2e`);
                      g.addColorStop(1, `${colors.chart}00`);
                      return g;
                    }
                  : undefined,
              }),
          // No reading markers: the line is the reading (DESIGN.md §5).
          points: { show: false },
        },
      ],
      hooks: {
        draw: isBool ? [] : [drawThresholds],
        // A drag-zoom (a non-empty selection) stops the axis following now.
        setSelect: [
          (u) => {
            if (u.select.width > 0 && followRef.current) {
              followRef.current = false;
              // After uPlot applies the zoom: redraw undecimated, keeping it.
              setTimeout(() => redrawRef.current(), 0);
            }
          },
        ],
      },
    };

    const plot = new uPlot(opts, chartDataRef.current(), containerRef.current);
    plotRef.current = plot;
    pinX(plot);
    // Runs after uPlot's own double-click reset (which fits to the data), so
    // the axis goes back to the full window ending now.
    const onDoubleClick = () => {
      followRef.current = true;
      pinX(plot);
    };
    plot.over.addEventListener("dblclick", onDoubleClick);

    return () => {
      plot.over.removeEventListener("dblclick", onDoubleClick);
      plot.destroy();
      plotRef.current = null;
    };
    // The series is intentionally not a dependency — fetches and live ticks
    // go through redraw() (setData) so they don't tear down/rebuild the plot
    // (and lose zoom/pan state).
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [colors, metric, meta, anyOn, thresholds, fillHeight]);

  // A new range follows now again, and the axis slides on a timer so it
  // moves between readings too.
  useEffect(() => {
    followRef.current = true;
    if (plotRef.current) pinX(plotRef.current);
    const id = setInterval(() => {
      if (followRef.current && plotRef.current) pinX(plotRef.current);
    }, slideIntervalMs(rangeMs));
    return () => clearInterval(id);
  }, [rangeMs]);

  useEffect(() => {
    if (!containerRef.current) return;
    const observer = new ResizeObserver(() => {
      if (plotRef.current && containerRef.current) {
        plotRef.current.setSize({
          width: containerRef.current.clientWidth,
          height: fillHeight ? containerRef.current.clientHeight : plotHeight,
        });
      }
    });
    observer.observe(containerRef.current);
    return () => observer.disconnect();
  }, [fillHeight, plotHeight]);

  const aggregatedLabel = (isBool ? BOOL_RESOLUTION_LABEL : RESOLUTION_LABEL)[resolution];

  return (
    <div className={`flex flex-col gap-2 ${fillHeight ? "h-full min-h-0" : ""}`}>
      <div className="flex items-center justify-between empty:hidden">
        {controlledRange == null ? (
        // The control-height segmented control (DESIGN.md §3), as on the dashboard header.
        <SegmentedControl
          ariaLabel={tr("chart.range")}
          value={String(rangeMs)}
          onChange={(v) => setRangeMs(Number(v))}
          options={RANGE_OPTIONS.map((opt) => ({ value: String(opt.ms), label: opt.label }))}
        />
        ) : (
          null
        )}
        {aggregatedLabel && (
          <span className="text-xs text-ink-muted" title={tr("chart.tooWide")}>
            {tr("chart.aggregated", { how: aggregatedLabel })}
          </span>
        )}
      </div>

      {isLoading && <LoadingSkeleton rows={1} rowClassName={isBool ? "h-[140px]" : "h-[260px]"} />}

      {error && (
        <ErrorState
          message={error instanceof ApiRequestError ? error.message : tr("chart.loadFailed")}
        />
      )}

      {/* The measured element is the *inner* unpadded div, not this padded
          wrapper: sizing uPlot to a padded box's clientWidth makes its canvas
          wider than the space it sits in, and flex items' default
          min-width:auto lets that overshoot ratchet the layout wider on every
          ResizeObserver tick — the "chart keeps growing horizontally" bug.
          overflow-hidden + min-w-0 stop any residual off-by-one from doing the
          same.
          An empty window keeps the frame (and its sliding axis), so the next
          reading appears in place instead of swapping in a whole chart. */}
      <div
        className={
          isLoading || error
            ? "hidden"
            : // On phones the frame goes: the chart already sits in a card, and
              // a second border and padding cost width a phone doesn't have.
              `relative min-w-0 overflow-hidden rounded-xl border border-border shadow-card bg-surface p-2 max-sm:rounded-none max-sm:border-0 max-sm:p-0 max-sm:shadow-none ${
                fillHeight ? "min-h-0 flex-1" : ""
              }`
        }
      >
        <div ref={containerRef} className={fillHeight ? "h-full min-h-0" : ""} />
        {!hasPoints && (
          <p className="pointer-events-none absolute inset-0 flex items-center justify-center text-xs text-ink-muted">
            {tr("chart.noReadings", { range: rangeLabel })}
          </p>
        )}
      </div>
    </div>
  );
}
