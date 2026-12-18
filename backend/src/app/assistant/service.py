"""The IO Driven assistant (docs/plans/alexa-voice-ai.md, PR 4): answers
questions about a workspace and proposes actuator commands, with Claude
(settings.assistant_model, Sonnet 5.5 by default) and the tools in
app.assistant.tools.

- API process only, never the hot path: rules keep running without it.
- A conversation lives in Redis for 30 minutes, keyed to one person in one
  workspace; the full message history (thinking blocks included) is replayed
  unchanged each turn.
- A command is never sent by the model: request_actuator_command parks it,
  and confirm_action sends it when the person says yes.
- One usage row per question (tokens only) for the monthly quota.
"""

import json
import logging
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal, cast

import anthropic
from anthropic.types.beta import (
    BetaMessage,
    BetaMessageParam,
    BetaTextBlockParam,
    BetaToolParam,
)
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.assistant import tools
from app.assistant.models import AssistantRequest
from app.config import settings
from app.redis import redis_client
from app.voice import service as voice

log = logging.getLogger(__name__)

Channel = Literal["web", "alexa"]
CONVERSATION_TTL_SECONDS = 1800
MAX_ROUNDS = 8
MAX_TOKENS = 4096
FALLBACK_BETA = "server-side-fallback-2026-07-01"

SYSTEM_PROMPT = """\
You are the assistant inside IO Driven, an IoT platform. You help the people of one \
workspace understand and control their devices: ESP32 boards with sensors (readings such \
as temperature or humidity) and actuators (relays, valves, dimmers), automation rules, and \
alerts.

How to answer:
- Get facts from the tools; never guess a device, a reading or a rule. If the tools don't \
have it, say so.
- A reading marked stale is unknown. Say there is no recent reading; never give the old \
value as the current one. An offline device can't be controlled until it reconnects.
- Keep answers short and concrete: the numbers and names the person needs, with units.
- Answer in the language given in the context line of the message.
- To switch or set an actuator, call request_actuator_command. It doesn't send anything: \
the person confirms first. Never say a command was carried out unless a later message \
says it was confirmed and acknowledged. Mention that a rule may change the actuator again \
if one controls it.
- You can't save rules, devices or dashboards. When someone wants an automation, prepare \
it with suggest_rule if one of its recipes fits, and tell them to open it, review and \
save it; otherwise point them to the Rules page. For devices and dashboards, point to the \
Devices or Dashboards page.
- On the voice channel, answer in one to three short spoken sentences, with no lists, \
tables or formatting, and round numbers sensibly.
"""


class AssistantOffError(Exception):
    pass


class AssistantQuotaError(Exception):
    pass


class AssistantUnavailableError(Exception):
    pass


@dataclass(frozen=True)
class AskResult:
    conversation_id: str
    answer: str
    pending_action: tools.PendingAction | None
    rule_link: str | None = None


@dataclass(frozen=True)
class ConfirmResult:
    outcome: voice.CommandOutcome
    summary: str


_client: anthropic.AsyncAnthropic | None = None


def _anthropic() -> anthropic.AsyncAnthropic:
    global _client
    if _client is None:
        _client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key.get_secret_value())
    return _client


async def _create(messages: list[dict[str, Any]], effort: str) -> BetaMessage:
    """One Messages API call. The tools and the system prompt never change, so
    they form a cached prefix; `fallbacks="default"` reroutes a refused
    request server-side instead of failing it."""
    system: list[BetaTextBlockParam] = [
        {"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}
    ]
    return await _anthropic().beta.messages.create(
        model=settings.assistant_model,
        max_tokens=MAX_TOKENS,
        system=system,
        tools=cast(list[BetaToolParam], tools.TOOLS),
        messages=cast(list[BetaMessageParam], messages),
        output_config={"effort": cast(Any, effort)},
        cache_control={"type": "ephemeral"},
        betas=[FALLBACK_BETA],
        fallbacks="default",
    )


def enabled() -> bool:
    return bool(settings.anthropic_api_key.get_secret_value())


def _conversation_key(conversation_id: str) -> str:
    return f"assistant:conversation:{conversation_id}"


async def _load(
    conversation_id: str | None, tenant_id: uuid.UUID, user_id: uuid.UUID
) -> tuple[str, list[dict[str, Any]]]:
    if conversation_id:
        raw = await redis_client.get(_conversation_key(conversation_id))
        if raw is not None:
            data = json.loads(raw)
            if data.get("tenant_id") == str(tenant_id) and data.get("user_id") == str(user_id):
                return conversation_id, list(data["messages"])
    return secrets.token_urlsafe(16), []


async def _save(
    conversation_id: str, tenant_id: uuid.UUID, user_id: uuid.UUID, messages: list[dict[str, Any]]
) -> None:
    await redis_client.set(
        _conversation_key(conversation_id),
        json.dumps({"tenant_id": str(tenant_id), "user_id": str(user_id), "messages": messages}),
        ex=CONVERSATION_TTL_SECONDS,
    )


async def used_this_month(session: AsyncSession, tenant_id: uuid.UUID) -> int:
    start = datetime.now(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return (
        await session.scalar(
            select(func.count())
            .select_from(AssistantRequest)
            .where(AssistantRequest.tenant_id == tenant_id, AssistantRequest.created_at >= start)
        )
        or 0
    )


def _context_line(workspace: str, channel: Channel, locale: str) -> str:
    language = "Spanish" if locale.startswith("es") else "English"
    now = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    return (
        f"[Context] Workspace: {workspace}. Channel: {'voice' if channel == 'alexa' else 'web'}. "
        f"Language: {language}. Now: {now}."
    )


def _text_of(message: BetaMessage) -> str:
    return "\n".join(b.text for b in message.content if b.type == "text").strip()


async def ask(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    *,
    question: str,
    conversation_id: str | None,
    channel: Channel,
    locale: str,
    can_control: bool,
) -> AskResult:
    if not enabled():
        raise AssistantOffError
    if await used_this_month(session, tenant_id) >= settings.assistant_monthly_limit:
        raise AssistantQuotaError
    conversation_id, messages = await _load(conversation_id, tenant_id, user_id)
    workspace = await voice.workspace_name(session, tenant_id)
    messages.append(
        {
            "role": "user",
            "content": [
                {"type": "text", "text": _context_line(workspace, channel, locale)},
                {"type": "text", "text": question.strip()[:2000]},
            ],
        }
    )
    ctx = tools.ToolContext(session, tenant_id, user_id, can_control)
    effort = "low" if channel == "alexa" else "medium"
    usage = {"input": 0, "output": 0, "cache_read": 0}
    answer = ""
    try:
        for _ in range(MAX_ROUNDS):
            response = await _create(messages, effort)
            usage["input"] += response.usage.input_tokens or 0
            usage["output"] += response.usage.output_tokens or 0
            usage["cache_read"] += response.usage.cache_read_input_tokens or 0
            messages.append(
                {
                    "role": "assistant",
                    "content": [
                        b.model_dump(mode="json", exclude_none=True) for b in response.content
                    ],
                }
            )
            if response.stop_reason == "refusal":
                answer = _text_of(response) or (
                    "No puedo ayudar con eso."
                    if locale.startswith("es")
                    else "I can't help with that."
                )
                break
            if response.stop_reason == "pause_turn":
                continue
            if response.stop_reason != "tool_use":
                answer = _text_of(response)
                break
            results: list[dict[str, Any]] = []
            for block in response.content:
                if block.type != "tool_use":
                    continue
                try:
                    output = await tools.run(ctx, block.name, dict(block.input or {}))
                    results.append(
                        {
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": json.dumps(output, default=str),
                        }
                    )
                except tools.ToolError as exc:
                    results.append(
                        {
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": str(exc),
                            "is_error": True,
                        }
                    )
            messages.append({"role": "user", "content": results})
        else:
            answer = _text_of(response)
    except anthropic.RateLimitError as exc:
        log.warning("assistant rate limited for tenant %s", tenant_id)
        raise AssistantUnavailableError from exc
    except anthropic.APIStatusError as exc:
        log.warning("assistant API error %s for tenant %s", exc.status_code, tenant_id)
        raise AssistantUnavailableError from exc
    except anthropic.APIConnectionError as exc:
        log.warning("assistant unreachable for tenant %s", tenant_id)
        raise AssistantUnavailableError from exc
    finally:
        session.add(
            AssistantRequest(
                tenant_id=tenant_id,
                user_id=user_id,
                channel=channel,
                input_tokens=usage["input"],
                output_tokens=usage["output"],
                cache_read_tokens=usage["cache_read"],
            )
        )
        await session.flush()

    await _save(conversation_id, tenant_id, user_id, messages)
    return AskResult(conversation_id, answer, ctx.pending, ctx.rule_link)


async def confirm_action(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    action_id: str,
    *,
    conversation_id: str | None = None,
    timeout: float = 6.0,
) -> ConfirmResult | None:
    """Send a command the assistant proposed, once the person said yes. None
    when the proposal is unknown, expired, used or someone else's."""
    action = await tools.take_pending(action_id, tenant_id, user_id)
    if action is None:
        return None
    result = await voice.command_and_wait(
        session,
        tenant_id,
        user_id,
        action.device_id,
        action.actuator,
        action.value,
        source="assistant",
        timeout=timeout,
    )
    if conversation_id:
        cid, messages = await _load(conversation_id, tenant_id, user_id)
        if cid == conversation_id and messages:
            messages.append(
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": f"[Result] The person confirmed {action.summary}. "
                            f"Outcome: {result.outcome}.",
                        }
                    ],
                }
            )
            await _save(conversation_id, tenant_id, user_id, messages)
    return ConfirmResult(result.outcome, action.summary)
