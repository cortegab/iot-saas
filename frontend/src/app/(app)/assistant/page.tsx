"use client";

import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import Link from "next/link";
import { Sparkles } from "lucide-react";
import { useApi } from "@/hooks/useApi";
import { useApiSWR } from "@/hooks/useApiSWR";
import { Button, buttonClassName } from "@/components/ui/Button";
import { Callout } from "@/components/ui/Callout";
import { EmptyState } from "@/components/ui/EmptyState";
import { LoadingSkeleton } from "@/components/ui/LoadingSkeleton";
import { PageHeader } from "@/components/ui/PageHeader";
import { Textarea } from "@/components/ui/Textarea";
import { ApiRequestError } from "@/lib/api-client";
import { safeNext } from "@/lib/safe-next";
import { useT } from "@/lib/i18n";
import type { components } from "@/types/api";

type Status = components["schemas"]["AssistantStatusResponse"];
type Ask = components["schemas"]["AskResponse"];
type Confirm = components["schemas"]["ConfirmResponse"];

const OUTCOMES = ["acked", "timeout", "offline", "not_found", "invalid", "expired"] as const;
type Outcome = (typeof OUTCOMES)[number];

interface Turn {
  id: number;
  question: string;
  answer?: string;
  error?: string;
  pending?: { id: string; summary: string };
  /** Confirm/Cancel's result, once chosen. */
  result?: Outcome | "cancelled";
  ruleLink?: string | null;
}

/** Assistant (DESIGN.md §4, Alexa + AI plan PR 5): a chat about the
 * workspace. Commands are only proposed; Confirm sends them. */
export default function AssistantPage() {
  const t = useT();
  const api = useApi();
  const { data: status, mutate: refreshStatus } = useApiSWR<Status>("/assistant/status");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [quotaHit, setQuotaHit] = useState(false);
  const nextId = useRef(1);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => end.current?.scrollIntoView({ block: "end", behavior: "smooth" }), [turns]);

  function update(id: number, patch: Partial<Turn>) {
    setTurns((all) => all.map((turn) => (turn.id === id ? { ...turn, ...patch } : turn)));
  }

  async function send(text: string) {
    const question = text.trim();
    if (!question || busy) return;
    const id = nextId.current++;
    setTurns((all) => [...all, { id, question }]);
    setDraft("");
    setBusy(true);
    try {
      const res = await api.query<Ask>("/assistant/ask", { question, conversation_id: conversationId });
      setConversationId(res.conversation_id);
      update(id, { answer: res.answer, pending: res.pending_action ?? undefined, ruleLink: res.rule_link });
    } catch (err) {
      if (err instanceof ApiRequestError && err.status === 429) setQuotaHit(true);
      update(id, { error: err instanceof ApiRequestError ? err.message : t("assistant.failed") });
    } finally {
      setBusy(false);
      void refreshStatus();
    }
  }

  async function decide(turn: Turn, confirm: boolean) {
    if (!turn.pending) return;
    if (!confirm) {
      update(turn.id, { result: "cancelled" });
      return;
    }
    update(turn.id, { result: undefined });
    try {
      const res = await api.post<Confirm>(`/assistant/actions/${turn.pending.id}/confirm`, {
        conversation_id: conversationId,
      });
      const outcome = (OUTCOMES as readonly string[]).includes(res.outcome) ? (res.outcome as Outcome) : "timeout";
      update(turn.id, { result: outcome });
    } catch (err) {
      update(turn.id, { result: err instanceof ApiRequestError && err.status === 404 ? "expired" : "timeout" });
    }
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      void send(draft);
    }
  }

  function restart() {
    setTurns([]);
    setConversationId(null);
  }

  const off = status !== undefined && !status.enabled;
  const outOfQuestions = quotaHit || (status !== undefined && status.used_this_month >= status.monthly_limit);

  return (
    <div className="mx-auto flex w-full max-w-[760px] flex-col gap-6">
      <PageHeader
        inline
        title={t("assistant.title")}
        description={t("assistant.description")}
        meta={status?.enabled ? t("assistant.usage", { used: status.used_this_month, limit: status.monthly_limit }) : undefined}
        actions={
          turns.length > 0 ? (
            <Button variant="secondary" onClick={restart} disabled={busy}>
              {t("assistant.newConversation")}
            </Button>
          ) : undefined
        }
      />

      {status === undefined ? (
        <LoadingSkeleton rows={2} rowClassName="h-10" />
      ) : off ? (
        <EmptyState icon={<Sparkles aria-hidden size={20} />} title={t("assistant.offTitle")} description={t("assistant.offBody")} />
      ) : (
        <>
          <ol aria-live="polite" className="flex flex-col gap-5">
            {turns.map((turn) => (
              <li key={turn.id} className="flex flex-col gap-2.5">
                <p className="ml-auto max-w-[85%] whitespace-pre-wrap rounded-lg bg-surface-muted px-3.5 py-2.5 text-sm text-ink">
                  <span className="sr-only">{t("assistant.you")}: </span>
                  {turn.question}
                </p>
                {turn.error ? (
                  <p role="alert" className="text-sm text-status-error">
                    {turn.error}
                  </p>
                ) : turn.answer === undefined ? (
                  <LoadingSkeleton rows={1} rowClassName="h-5 w-2/3" />
                ) : (
                  <p className="whitespace-pre-wrap text-sm leading-relaxed text-ink">{turn.answer}</p>
                )}
                {turn.pending &&
                  (turn.result ? (
                    <p className="text-meta text-ink-muted">
                      {turn.pending.summary} · {t(turn.result === "cancelled" ? "assistant.cancelled" : `assistant.outcome.${turn.result}`)}
                    </p>
                  ) : (
                    <Callout title={turn.pending.summary}>
                      <div className="mt-2 flex gap-2">
                        <Button onClick={() => void decide(turn, true)}>{t("assistant.confirm")}</Button>
                        <Button variant="secondary" onClick={() => void decide(turn, false)}>
                          {t("assistant.cancel")}
                        </Button>
                      </div>
                    </Callout>
                  ))}
                {turn.ruleLink && (
                  <div>
                    <Link href={safeNext(turn.ruleLink)} className={buttonClassName({ variant: "secondary" })}>
                      {t("assistant.openRule")}
                    </Link>
                  </div>
                )}
              </li>
            ))}
          </ol>
          <div ref={end} />

          {outOfQuestions ? (
            <EmptyState size="sm" title={t("assistant.quotaTitle")} description={t("assistant.quotaBody")} />
          ) : (
            <div className="flex flex-col gap-2.5">
              {turns.length === 0 && (
                <div className="flex flex-wrap gap-2">
                  {(["one", "two", "three"] as const).map((k) => (
                    <Button key={k} variant="secondary" onClick={() => void send(t(`assistant.examples.${k}`))}>
                      {t(`assistant.examples.${k}`)}
                    </Button>
                  ))}
                </div>
              )}
              <Textarea
                aria-label={t("assistant.placeholder")}
                placeholder={t("assistant.placeholder")}
                value={draft}
                maxLength={2000}
                rows={3}
                onChange={(e) => setDraft(e.target.value)}
                onKeyDown={onKeyDown}
              />
              <div className="flex items-center justify-between gap-3">
                <p className="text-meta text-ink-muted">{t("assistant.footnote")}</p>
                <Button onClick={() => void send(draft)} disabled={busy || !draft.trim()}>
                  {busy ? t("assistant.sending") : t("assistant.send")}
                </Button>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
