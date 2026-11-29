"use client";

/**
 * Create/edit a rule in one of two equivalent views over the same RuleDraft:
 * Form (conditions and actions as rows that open sheets) and Ladder (a
 * PLC-style rung). Switching is lossless — both edit the draft through the
 * same `rule-draft` operations.
 *
 * DESIGN.md §9.2 (demo H): Name and Status, then the editable sentence, then
 * tabs When · If · Then · Behaviour (· Activity on a saved rule), kept in
 * `?tab=`. Form / Ladder switches inside If and Then. The editor holds the
 * 760px column; the preview opens from its Preview button in a sheet, at every
 * width. One save bar.
 */

import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Activity, AlertCircle, Check, ChevronLeft, ChevronRight } from "lucide-react";
import { useApi } from "@/hooks/useApi";
import { useWorkspace } from "@/hooks/useWorkspace";
import { Button } from "@/components/ui/Button";
import { Tag } from "@/components/ui/Badge";
import { SwitchField } from "@/components/ui/Switch";
import { Field } from "@/components/ui/Field";
import { Input } from "@/components/ui/Input";
import { ItemSheet } from "@/components/ui/ItemSheet";
import { SegmentedControl } from "@/components/ui/SegmentedControl";
import { Stepper } from "@/components/ui/Stepper";
import { Tabs } from "@/components/ui/Tabs";
import { ApiRequestError } from "@/lib/api-client";
import { cn } from "@/lib/cn";
import { contacts, draftFromRule, draftToRequest, emptyDraft, isReadingRule, validateDraft, type RuleDraft } from "@/lib/rule-draft";
import { MAX_NAME, sectionIssues, type RuleSection } from "@/lib/rule-preview";
import { useConfirm } from "@/components/ui/ConfirmDialog";
import { useToast } from "@/components/ui/Toast";
import { useUnsavedGuard } from "@/components/editor/useUnsavedGuard";
import { EditableSentence } from "./EditableSentence";
import { LadderCanvas, LadderSheet, liveSelection, type EditorSelection } from "@/components/rules/ladder/LadderMode";
import type { components } from "@/types/api";
import { BehaviourSection, ConditionSection, IntervalField, ThenSection, WhenSection } from "./FormMode";
import { RulePreview } from "./RulePreview";
import { SAVE_BAR } from "@/components/editor/save-bar";
import { useRuleCatalog } from "./useRuleCatalog";
import { useInterfaceMode } from "@/hooks/useInterfaceMode";
import { tActive as tr } from "@iodriven/shared/i18n";

type RuleResponse = components["schemas"]["RuleResponse"];
type RuleVersionResponse = components["schemas"]["RuleVersionResponse"];
type EditorMode = "form" | "ladder";
type RuleTab = "basics" | "when" | "if" | "then" | "behaviour" | "activity" | "review";

const MODE_KEY = "rule-editor-mode";
const TAB_LABEL: Record<RuleTab, string> = {
  get basics() { return tr("editor.frame.tabs.basics"); },
  get when() { return tr("editor.frame.tabs.when"); },
  get if() { return tr("editor.frame.tabs.if"); },
  get then() { return tr("editor.frame.tabs.then"); },
  get behaviour() { return tr("editor.frame.tabs.behaviour"); },
  get activity() { return tr("editor.frame.tabs.activity"); },
  get review() { return tr("editor.frame.tabs.review"); },
};
// A new rule is a wizard (DESIGN.md §9.1): one question per step. Behaviour
// is only for rules on a reading; the others keep their one timer in Then.
const QUESTION: Partial<Record<RuleTab, [string, string]>> = {
  get when(): [string, string] { return [tr("editor.frame.whenQ"), tr("editor.frame.whenSub")]; },
  get if(): [string, string] { return [tr("editor.frame.ifQ"), tr("editor.frame.ifSub")]; },
  get then(): [string, string] { return [tr("editor.frame.thenQ"), tr("editor.frame.thenSub")]; },
  get review(): [string, string] { return [tr("editor.frame.reviewQ"), tr("editor.frame.reviewSub")]; },
};
const BEHAVIOUR_QUESTION = (hardware: boolean): [string, string] => [
  tr("editor.frame.behaviourQ"),
  hardware ? tr("editor.frame.behaviourHardware") : tr("editor.frame.behaviourAlerts"),
];
// The rule page's older tab names (Logic / Activity, before them Simulate / Versions).
// A rule page link to Behaviour on a rule without one lands on Then.
const OLD_TABS: Record<string, RuleTab> = { edit: "if", simulate: "if", versions: "activity" };

function readMode(): EditorMode {
  try {
    return window.localStorage.getItem(MODE_KEY) === "ladder" ? "ladder" : "form";
  } catch {
    return "form";
  }
}

function writeMode(mode: EditorMode) {
  try {
    window.localStorage.setItem(MODE_KEY, mode);
  } catch {
    // Private mode / blocked storage — the choice just isn't remembered.
  }
}

export function RuleEditor({
  deviceId,
  existing,
  initialDraft,
  onSaved,
  onCancel,
  activity,
  header,
  consequence,
  basicsExtra,
  readOnly = false,
}: {
  /** Seeds the first condition and action device for a new rule. */
  deviceId?: string;
  existing?: RuleResponse;
  /** A new rule's starting point (a recipe), or a version restored over an
   * existing rule; blank / the saved rule otherwise. */
  initialDraft?: RuleDraft;
  onSaved: (saved: RuleResponse) => void;
  /** A new rule's way back (e.g. to the recipes). */
  onCancel?: () => void;
  /** A saved rule's Activity tab: recent firings, then Versions. */
  activity?: ReactNode;
  /** A saved rule's page header, given the live sentence for its
   * description (DESIGN.md §9.3), so the tabs sit right under it. */
  header?: (sentence: ReactNode) => ReactNode;
  /** A saved rule's "what saving touches", under Basics. */
  consequence?: string;
  /** More for a saved rule's Basics (a manual rule's "Clients can run it"). */
  basicsExtra?: ReactNode;
  /** Viewers (no rules.write): every field shows, nothing can change, no
   * save bar (DESIGN.md §7's view-only editor). */
  readOnly?: boolean;
}) {
  const api = useApi();
  const catalog = useRuleCatalog();
  // The baseline is what's saved; a restored version (initialDraft over an
  // existing rule) starts as unsaved changes against it.
  const [baseline, setBaseline] = useState<RuleDraft>(() => (existing ? draftFromRule(existing) : (initialDraft ?? emptyDraft(deviceId ?? ""))));
  const [draft, setDraft] = useState<RuleDraft>(() => (existing && initialDraft ? initialDraft : baseline));
  const [storedMode, setMode] = useState<EditorMode>("form");
  // Simple view (DESIGN.md §15a): the form only, never the ladder.
  const { simple } = useInterfaceMode();
  const mode: EditorMode = simple ? "form" : storedMode;
  const [selection, setSelection] = useState<EditorSelection>({ kind: "when" });
  const [previewOpen, setPreviewOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const toast = useToast();
  const { confirm, dialog } = useConfirm();
  const isNew = !existing;
  const nameRef = useRef<HTMLInputElement>(null);

  const wizard = isNew;
  const reading = isReadingRule(draft);
  const hardware = draft.actions.some((a) => a.kind === "actuator");
  const tabs: RuleTab[] = [
    ...(wizard ? [] : (["basics"] as const)),
    "when",
    "if",
    "then",
    ...(reading ? (["behaviour"] as const) : []),
    ...(wizard ? (["review"] as const) : activity ? (["activity"] as const) : []),
  ];
  const defaultTab: RuleTab = isNew ? "when" : "basics";
  const [tab, setTabState] = useState<RuleTab>(() => {
    if (typeof window === "undefined" || wizard) return defaultTab;
    const raw = new URLSearchParams(window.location.search).get("tab") ?? "";
    const t = (OLD_TABS[raw] ?? raw) as RuleTab;
    if (t === "behaviour" && !tabs.includes(t)) return "then";
    return tabs.includes(t) ? t : defaultTab;
  });
  /** The tab a problem shows on: the name is on Basics (Review while
   * creating); Behaviour's timer is in Then when there's no Behaviour tab. */
  const tabOf = useCallback(
    (section: RuleSection): RuleTab => (section === "name" ? (wizard ? "review" : "basics") : section === "behaviour" && !reading ? "then" : section),
    [wizard, reading],
  );
  const questionRef = useRef<HTMLHeadingElement>(null);
  const stepIndex = Math.max(0, tabs.indexOf(tab));
  // DESIGN.md §5 Wizard: a step is marked red only once it has been visited
  // (or a Create was refused), never before the author has seen it.
  const [visited, setVisited] = useState<Set<RuleTab>>(() => new Set([defaultTab]));
  const [revealAll, setRevealAll] = useState(false);
  const setTab = useCallback(
    (next: RuleTab) => {
      setTabState(next);
      setVisited((v) => (v.has(next) ? v : new Set(v).add(next)));
      // A wizard's step isn't in the URL; it moves focus to its question.
      if (wizard) {
        window.requestAnimationFrame(() => {
          window.scrollTo({ top: 0 });
          questionRef.current?.focus();
        });
        return;
      }
      const url = new URL(window.location.href);
      if (next === defaultTab) url.searchParams.delete("tab");
      else url.searchParams.set("tab", next);
      window.history.replaceState(window.history.state, "", url);
    },
    [defaultTab, wizard],
  );

  const dirty = useMemo(() => JSON.stringify(draft) !== JSON.stringify(baseline), [draft, baseline]);
  const issues = useMemo(() => sectionIssues(draft), [draft]);
  const blocking = issues.filter((i) => i.blocking);
  // What the wizard shows: problems on steps already seen (all of them once
  // Create was refused). Editing shows every problem.
  const shown = wizard && !revealAll ? blocking.filter((i) => visited.has(tabOf(i.section))) : blocking;
  const { confirmLeave, dialog: guardDialog } = useUnsavedGuard(dirty, existing?.name ?? "this rule");

  // A new rule's schedule defaults to the workspace time zone, which may
  // arrive after the draft is created. Once the author picks "schedule",
  // their own choice stands.
  const { data: workspace } = useWorkspace();
  const workspaceTz = workspace?.timezone;
  useEffect(() => {
    if (existing || !workspaceTz) return;
    const tz = (d: RuleDraft) => (d.when.type === "schedule" ? d : { ...d, when: { ...d.when, timezone: workspaceTz } });
    setDraft(tz);
    setBaseline(tz);
  }, [existing, workspaceTz]);

  // Read after mount — localStorage isn't available during server render.
  useEffect(() => setMode(readMode()), []);

  function changeMode(next: EditorMode) {
    setMode(next);
    writeMode(next);
  }

  const live = liveSelection(draft, selection);

  // The trigger changed away from a reading while Behaviour was open: its
  // timer is in Then now.
  useEffect(() => {
    if (tab === "behaviour" && !reading) setTab("then");
  }, [tab, reading, setTab]);

  /** Go to a section: its tab (and, in Ladder, its element on the rung). */
  const goTo = useCallback(
    (section: RuleSection) => {
      if (section === "name") {
        setTab(tabOf(section));
        window.requestAnimationFrame(() => nameRef.current?.focus());
        return;
      }
      setTab(tabOf(section));
      if (mode === "ladder") {
        const first = contacts(draft.condition)[0];
        setSelection(
          section === "when"
            ? { kind: "when" }
            : section === "if"
              ? first
                ? { kind: "node", id: first.id }
                : null
              : section === "then"
                ? draft.actions[0]
                  ? { kind: "action", id: draft.actions[0].id }
                  : { kind: "add-action" }
                : { kind: "timing" },
        );
      }
    },
    [mode, draft, setTab, tabOf],
  );

  /** Wizard Next: refused while this step has problems that block saving. */
  function next() {
    const stopping = blocking.filter((i) => tabOf(i.section) === tab);
    if (stopping.length > 0) {
      toast({ tone: "error", title: tr("ui.editor.fixFirst"), detail: stopping[0].message });
      return;
    }
    setTab(tabs[stepIndex + 1]);
  }

  async function save() {
    setError(null);
    // Blocking issues stop the save and take you to the first one (DESIGN.md §7).
    if (blocking.length > 0) {
      setRevealAll(true);
      goTo(blocking[0].section);
      toast({ tone: "error", title: `${blocking.length} to fix`, detail: blocking[0].message });
      return;
    }
    const problem = validateDraft(draft);
    if (problem) {
      setError(problem);
      return;
    }
    // A live rule acts on the next reading: say so before saving (§9.8).
    if (existing?.enabled) {
      const ok = await confirm(tr("editor.frame.applyBody", { name: existing.name }), {
        title: tr("editor.frame.applyTitle"),
        confirmLabel: tr("editor.frame.saveRule"),
        danger: false,
      });
      if (!ok) return;
    }
    setSubmitting(true);
    try {
      const body = draftToRequest(draft);
      // A save from a stale tab answers 409 instead of overwriting a newer edit.
      const saved = existing
        ? await api.patch<RuleResponse>(`/rules/${existing.id}`, { ...body, expected_updated_at: existing.updated_at ?? undefined })
        : await api.post<RuleResponse>(`/rules`, body);
      // The toast says what changed, from the version the save just wrote.
      let detail: string | undefined;
      try {
        const [latest] = await api.get<RuleVersionResponse[]>(`/rules/${saved.id}/versions`);
        if (existing && latest) detail = tr("editor.frame.changes", { count: latest.change_lines.length, list: latest.change_lines.join("; ") });
      } catch {
        // The save succeeded; only the summary is missing.
      }
      toast({ title: tr(existing ? "editor.frame.saved" : "editor.frame.created", { name: saved.name }), detail });
      // The editor stays on the record (DESIGN.md §7): what's saved is the new baseline.
      setBaseline(draft);
      onSaved(saved);
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : tr("editor.frame.saveFailed"));
    } finally {
      setSubmitting(false);
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    // Enter in a wizard step moves on; only Review creates.
    if (wizard && tab !== "review") next();
    else void save();
  }

  // Ctrl/⌘+S saves.
  const saveRef = useRef(save);
  saveRef.current = save;
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
        e.preventDefault();
        if (!document.querySelector('[role="alertdialog"]')) void saveRef.current();
      }
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  async function cancel() {
    if (onCancel && (await confirmLeave())) onCancel();
  }

  /** The sentence's "Open full condition": the If tab, in Form. */
  function openFull() {
    changeMode("form");
    setTab("if");
  }

  const nameFields = (
    <>
      <Field label={tr("rules.quick.name")} error={draft.name.trim().length > MAX_NAME ? tr("editor.frame.nameLong", { max: String(MAX_NAME) }) : undefined}>
        <Input ref={nameRef} value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} placeholder={tr("editor.frame.namePlaceholder")} />
      </Field>
      <SwitchField
        label={tr("editor.frame.status")}
        checked={draft.enabled}
        onChange={(enabled) => setDraft({ ...draft, enabled })}
        onLabel={tr("editor.frame.enabled")}
        offLabel={tr("editor.frame.disabled")}
        onHint={tr("rules.actions.enabledDetail")}
        offHint={tr("rules.actions.disabledDetail")}
      />
    </>
  );

  const question: [string, string] = tab === "behaviour" ? BEHAVIOUR_QUESTION(hardware) : (QUESTION[tab] ?? ["", ""]);
  const preview = <RulePreview draft={draft} catalog={catalog} ruleId={existing?.id} />;
  // The ladder is a diagram: on If and Then it may use the page's full width
  // (past the 760px column), so a wide rung stays legible.
  const canvasWide = mode === "ladder" && (tab === "if" || tab === "then");
  const tabIssues = (t: RuleTab) => issues.filter((i) => tabOf(i.section) === t);
  const modeSwitch = simple ? null : (
    <div className="flex flex-wrap items-center gap-2.5">
      <SegmentedControl
        ariaLabel={tr("editor.frame.view")}
        value={mode}
        onChange={changeMode}
        options={[
          { value: "form", label: tr("editor.frame.form") },
          {
            value: "ladder",
            label: (
              <span className="inline-flex items-center gap-1.5">
                {tr("rules.ladder")}
                <Tag tone="neutral" size="sm">
                  {tr("editor.frame.expert")}
                </Tag>
              </span>
            ),
          },
        ]}
      />
      {mode === "ladder" && <span className="text-meta text-ink-muted">{tr("editor.frame.clickElement")}</span>}
    </div>
  );
  // DESIGN.md §9.10: the trigger opens When and a timer Behaviour; the rest open their sheet.
  function pickOnRung(s: EditorSelection) {
    if (s?.kind === "when") {
      setSelection(null);
      setTab("when");
    } else if (s?.kind === "timing") {
      setSelection(null);
      setTab(tabOf("behaviour"));
    } else setSelection(s);
  }
  const ladder = (
    <>
      <LadderCanvas draft={draft} catalog={catalog} update={setDraft} selection={live} onSelect={pickOnRung} />
      <LadderSheet draft={draft} catalog={catalog} update={setDraft} selection={live} onSelect={pickOnRung} />
    </>
  );
  // Every tab stays mounted (hidden), so its fields keep their state.
  const panel = (t: RuleTab, children: ReactNode) => (
    <div key={t} role="tabpanel" id={`tabpanel-${t}`} aria-labelledby={`tab-${t}`} hidden={tab !== t} className="flex flex-col gap-4">
      {children}
    </div>
  );

  return (
    <>
      {header?.(
        <fieldset disabled={readOnly} className="contents">
          <EditableSentence draft={draft} catalog={catalog} update={setDraft} onOpenFull={openFull} inline />
        </fieldset>,
      )}
      <form onSubmit={handleSubmit} className="@container flex flex-1 flex-col gap-4">
        {readOnly && (
          <p className="max-w-[760px] rounded-lg bg-surface-raised px-3 py-2 text-meta text-ink-muted">{tr("editor.frame.viewOnly")}</p>
        )}
        {/* DESIGN.md §9.2: the 760px editor column every editor has; the
            preview is behind its button at every width. */}
        <div className="flex flex-col gap-4">
          <div className="flex min-w-0 max-w-[760px] flex-col gap-4">
            {wizard && (
              <Stepper
                current={stepIndex}
                steps={tabs.map((t) => ({ id: t, label: TAB_LABEL[t], issues: shown.filter((i) => tabOf(i.section) === t).length }))}
              />
            )}

            {/* The rule as a sentence (DESIGN.md §9.3): in a highlighted box
                while creating, the page header's description once saved. */}
            {wizard && (
              <div className="rounded-xl border border-accent/30 bg-accent-muted/60 px-4 py-3">
                <EditableSentence draft={draft} catalog={catalog} update={setDraft} onOpenFull={openFull} />
              </div>
            )}

            <div className="flex items-end gap-2">
              {wizard ? (
                <div className="flex min-w-0 flex-1 flex-col gap-1 pt-2">
                  <h2 ref={questionRef} tabIndex={-1} className="text-section font-semibold tracking-[-0.01em] text-ink outline-none">
                    {question[0]}
                  </h2>
                  <p className="text-ink-muted">{question[1]}</p>
                </div>
              ) : (
                <Tabs
                  ariaLabel={tr("editor.frame.sections")}
                  className="min-w-0 flex-1"
                  tabs={tabs.map((t) => {
                    const its = tabIssues(t);
                    const bad = its.filter((i) => i.blocking).length;
                    return { id: t, label: TAB_LABEL[t], issues: bad, warn: its.length > bad };
                  })}
                  active={tab}
                  onChange={(id) => setTab(id as RuleTab)}
                />
              )}
              {tab !== "review" && tab !== "basics" && tab !== "activity" && (
                <Button type="button" variant="secondary" size="sm" className="mb-1.5" onClick={() => setPreviewOpen(true)}>
                  <Activity aria-hidden size={14} />
                  {tr("editor.frame.preview")}
                </Button>
              )}
            </div>
          </div>

          <fieldset disabled={readOnly} className={cn("flex min-w-0 flex-col gap-4", !canvasWide && "max-w-[760px]")}>
            {!wizard &&
              panel(
                "basics",
                <>
                  <div className="grid items-start gap-x-4 gap-y-3 @min-[640px]:grid-cols-2">{nameFields}</div>
                  {consequence && <p className="text-meta text-ink-muted">{consequence}</p>}
                  {basicsExtra}
                </>,
              )}
            {panel("when", <WhenSection draft={draft} catalog={catalog} update={setDraft} />)}
            {panel(
              "if",
              <>
                {modeSwitch}
                {mode === "form" ? <ConditionSection draft={draft} catalog={catalog} update={setDraft} /> : tab === "if" && ladder}
              </>,
            )}
            {panel(
              "then",
              <>
                {modeSwitch}
                {mode === "form" ? <ThenSection draft={draft} catalog={catalog} update={setDraft} onGoBehaviour={() => setTab("behaviour")} /> : tab === "then" && ladder}
                {!reading && <IntervalField draft={draft} update={setDraft} hardware={hardware} />}
              </>,
            )}
            {reading && panel("behaviour", <BehaviourSection draft={draft} update={setDraft} />)}
            {activity && panel("activity", activity)}
            {wizard &&
              panel(
                "review",
                <>
                  <div className="grid items-start gap-x-4 gap-y-3 @min-[640px]:grid-cols-2">{nameFields}</div>
                  {/* "See what it would have done", before creating it. */}
                  <div className="flex flex-col gap-3">{preview}</div>
                </>,
              )}
          </fieldset>

        </div>

        {/* One save bar (DESIGN.md §7): always while creating; while editing,
            only once there is a change, a save or a problem. Activity has
            nothing to save. Unmounted, not hidden: toasts rise above any
            [data-savebar] in the page. */}
        {!readOnly && tab !== "activity" && (wizard || isNew || dirty || submitting || blocking.length > 0 || error) && (
        <div
          data-savebar
          className={cn(SAVE_BAR, !wizard && !isNew && "motion-safe:animate-[toastin_.15s_ease-out]")}
        >
          <div className="flex min-w-[150px] flex-1 flex-wrap items-center gap-2.5 text-meta text-ink-muted">
            <span aria-live="polite" className="inline-flex items-center gap-1.5">
              {submitting ? (
                tr("ui.saving")
              ) : isNew ? (
                tr("ui.editor.notCreated")
              ) : dirty ? (
                <>
                  <span aria-hidden className="h-2 w-2 rounded-full bg-status-pending" />
                  {tr("ui.editor.unsaved")}
                </>
              ) : (
                <>
                  <Check aria-hidden size={14} className="text-status-online" />
                  {tr("ui.editor.allSaved")}
                </>
              )}
            </span>
            {shown.length > 0 && (
              <button
                type="button"
                onClick={() => goTo(shown[0].section)}
                className="inline-flex h-7 items-center gap-[5px] rounded-full bg-status-error-surface px-2.5 text-xs font-semibold text-status-error"
              >
                <AlertCircle aria-hidden size={13} />
                {shown.length} to fix
              </button>
            )}
            {error && (
              <p role="alert" className="text-sm text-status-error">
                {error}
              </p>
            )}
          </div>
          {wizard ? (
            // The wizard (DESIGN.md §5): Back (the recipes, on the first step), then Next: {step}.
            <div className="flex items-center gap-2">
              {stepIndex > 0 ? (
                <Button type="button" variant="ghost" onClick={() => setTab(tabs[stepIndex - 1])}>
                  <ChevronLeft aria-hidden size={15} />
                  {tr("ui.back")}
                </Button>
              ) : (
                onCancel && (
                  <Button type="button" variant="ghost" onClick={() => void cancel()}>
                    <ChevronLeft aria-hidden size={15} />
                    {tr("rules.quick.recipes")}
                  </Button>
                )
              )}
              {stepIndex < tabs.length - 1 ? (
                // Keyed apart: React would otherwise reuse this element as the submit
                // button mid-click, and the click would create the rule.
                <Button key="next" type="button" onClick={next}>
                  {tr("ui.editor.nextStep", { step: TAB_LABEL[tabs[stepIndex + 1]] })}
                  <ChevronRight aria-hidden size={15} />
                </Button>
              ) : (
                <Button key="create" type="submit" disabled={submitting}>
                  {submitting ? tr("ui.saving") : tr("editor.frame.createRule")}
                </Button>
              )}
            </div>
          ) : (
            <div className="flex items-center gap-2">
              <Button type="button" variant="ghost" disabled={!dirty || submitting} onClick={() => setDraft(baseline)}>
                {tr("ui.discard")}
              </Button>
              <Button type="submit" disabled={submitting || !dirty}>
                {submitting ? tr("ui.saving") : tr("editor.frame.saveRule")}
              </Button>
            </div>
          )}
        </div>
        )}
      </form>
      <ItemSheet open={previewOpen} onClose={() => setPreviewOpen(false)} title={tr("editor.frame.preview")} sub={tr("editor.frame.previewSub")}>
        <div className="flex flex-col gap-3">{preview}</div>
      </ItemSheet>
      {dialog}
      {guardDialog}
    </>
  );
}
