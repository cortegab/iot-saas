"""Action-executor registry for the deferred (non-actuator) rule actions.

Actuator commands stay inline on the hot path in `rules/service.py` — they
never come here. Webhook and email actions are dispatched from a background
task (`rules/service.py::_run_deferred_action`) so a slow or failing endpoint
can no longer stall telemetry ingestion, and so they can be retried with
bounded exponential backoff.

Each executor is a pure `async execute(config, ctx) -> ActionResult`. The
retry loop (`execute_with_retry`) is here too; `_sleep` is a module-level
alias of `asyncio.sleep` so tests can neutralise the backoff.
"""

import asyncio
import hashlib
import hmac
import ipaddress
import json
import logging
import re
import socket
import time
import uuid
from dataclasses import dataclass
from typing import Any, NamedTuple, Protocol
from urllib.parse import urlsplit

import httpx

from app.config import settings
from app.notifications.email import EmailMessage, get_email_provider

log = logging.getLogger("rules.executors")

# Mirrors rules/service.py's constant — keep the two in sync if either moves.
_DETAIL_STRING_MAX = 500

# Default: 4 attempts (initial + 3 retries), ~7s of backoff worst case.
_BACKOFF_SCHEDULE: tuple[float, ...] = (1.0, 2.0, 4.0)
_DEFAULT_TIMEOUT_S = 5.0

_sleep = asyncio.sleep


class ActionResult(NamedTuple):
    status: str  # "success" | "failed"
    detail: dict[str, Any]


@dataclass(frozen=True)
class ActionContext:
    tenant_id: uuid.UUID
    rule_id: uuid.UUID
    rule_name: str


def _truncate(value: str) -> str:
    return value[:_DETAIL_STRING_MAX]


def parse_retry(config: dict[str, Any]) -> tuple[int, float]:
    """(max_attempts, per-attempt timeout_s) from an action's optional
    `retry` block, clamped to sane bounds. Mirrors schemas.RetryConfig."""
    retry = config.get("retry") or {}
    max_attempts = retry.get("max_attempts", len(_BACKOFF_SCHEDULE) + 1)
    max_attempts = max(2, min(6, int(max_attempts)))
    timeout_s = config.get("timeout_s") or retry.get("timeout_s") or _DEFAULT_TIMEOUT_S
    timeout_s = max(1.0, min(30.0, float(timeout_s)))
    return max_attempts, timeout_s


class Executor(Protocol):
    async def execute(self, config: dict[str, Any], ctx: ActionContext) -> ActionResult: ...


class BlockedDestinationError(Exception):
    pass


async def _resolve(host: str, port: int) -> list[str]:
    loop = asyncio.get_running_loop()
    infos = await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return [str(info[4][0]) for info in infos]


async def check_webhook_destination(url: str) -> None:
    """Refuse a webhook that would reach this server's own network: only
    http(s) to hosts whose every address is public. Raises
    BlockedDestinationError with the reason. (The address is checked when the
    webhook runs; a DNS answer that changes between this check and the
    connection is a residual risk.)"""
    parsed = urlsplit(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise BlockedDestinationError("only http and https URLs with a host can be called")
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        addresses = await _resolve(parsed.hostname, port)
    except OSError as exc:
        raise BlockedDestinationError(f"{parsed.hostname} doesn't resolve") from exc
    for raw in addresses:
        ip = ipaddress.ip_address(raw.split("%")[0])
        if not ip.is_global or ip.is_multicast:
            # The resolved address stays out of the message: it would tell a
            # workspace admin which internal hosts exist (QA 2026-11-28).
            raise BlockedDestinationError(
                f"{parsed.hostname} isn't a public address, so it can't be called"
            )


# ---- Webhook payloads (QA remediation R5) ----------------------------------
# A firing hands the webhook its event in config["_event"] and the workspace's
# signing secret in config["_secret"] (rules/service.py). Neither is ever
# stored with the rule.

USER_AGENT = "IODriven-Webhook/1.0"
_PLACEHOLDER = re.compile(r"\{\{\s*([a-z_]+)\s*\}\}")
PLACEHOLDERS = ("rule", "rule_id", "device", "device_id", "metric", "value", "event", "time")


def render_body(body: object, event: dict[str, Any]) -> object:
    """The typed body with {{placeholders}} filled from the event. A string
    that is exactly one placeholder takes the value as it is ("{{value}}" stays
    a number); inside longer text it's written out. Unknown names are left as
    typed, so a body that means "{{x}}" literally still works."""
    if isinstance(body, dict):
        return {k: render_body(v, event) for k, v in body.items()}
    if isinstance(body, list):
        return [render_body(v, event) for v in body]
    if not isinstance(body, str):
        return body
    whole = _PLACEHOLDER.fullmatch(body.strip())
    if whole and whole.group(1) in event:
        return event[whole.group(1)]

    def fill(match: re.Match[str]) -> str:
        name = match.group(1)
        if name not in event:
            return match.group(0)
        value = event[name]
        return "" if value is None else str(value)

    return _PLACEHOLDER.sub(fill, body)


def signature_header(secret: str, timestamp: int, body: bytes) -> str:
    """X-IODriven-Signature: `t=<unix seconds>,v1=<hex HMAC-SHA256 of
    "<t>.<body>">`. Receivers recompute it with the same secret and reject
    old timestamps (docs/webhooks.md)."""
    mac = hmac.new(secret.encode(), f"{timestamp}.".encode() + body, hashlib.sha256)
    return f"t={timestamp},v1={mac.hexdigest()}"


def webhook_request(config: dict[str, Any], now: float) -> tuple[bytes, dict[str, str]]:
    """The exact bytes and headers a webhook sends."""
    event: dict[str, Any] = dict(config.get("_event") or {})
    body = render_body(config.get("body", {}), event)
    raw = json.dumps(body, separators=(",", ":"), default=str).encode()
    headers = {"Content-Type": "application/json", "User-Agent": USER_AGENT}
    for header, key in (
        ("X-IODriven-Event", "event"),
        ("X-IODriven-Rule-Id", "rule_id"),
        ("X-IODriven-Device-Id", "device_id"),
        ("X-IODriven-Delivery-Id", "delivery_id"),
    ):
        if event.get(key):
            headers[header] = str(event[key])
    secret = config.get("_secret")
    if secret:
        headers["X-IODriven-Signature"] = signature_header(str(secret), int(now), raw)
    return raw, headers


class WebhookExecutor:
    async def execute(self, config: dict[str, Any], ctx: ActionContext) -> ActionResult:
        _, timeout_s = parse_retry(config)
        url = str(config["url"])
        started = time.monotonic()
        if settings.webhook_check_destination:
            try:
                await check_webhook_destination(url)
            except BlockedDestinationError as exc:
                # Not retried: the same URL would be refused again.
                return ActionResult(
                    "failed",
                    {"url": _truncate(url), "error": _truncate(f"blocked: {exc}"), "blocked": True},
                )
        try:
            raw, headers = webhook_request(config, time.time())
            async with httpx.AsyncClient(timeout=timeout_s) as client:
                response = await client.post(url, content=raw, headers=headers)
        except httpx.HTTPError as exc:
            return ActionResult(
                "failed",
                {
                    "url": _truncate(url),
                    "error": _truncate(str(exc)),
                    "elapsed_ms": _elapsed(started),
                },
            )
        detail = {
            "url": _truncate(url),
            "status_code": response.status_code,
            "elapsed_ms": _elapsed(started),
        }
        # 4xx = delivered but rejected by the endpoint — not worth retrying.
        # 5xx / network / timeout = retry-worthy failure.
        status = "failed" if response.status_code >= 500 else "success"
        return ActionResult(status, detail)


class EmailExecutor:
    async def execute(self, config: dict[str, Any], ctx: ActionContext) -> ActionResult:
        # A provider send failure raises — execute_with_retry catches it,
        # records the error, and retries with backoff.
        recipients: list[str] = list(config["to"])
        message = EmailMessage(
            to=recipients, subject=str(config["subject"]), body=str(config["body"])
        )
        await get_email_provider().send(message)
        return ActionResult("success", {"recipients_count": len(recipients)})


def _elapsed(started: float) -> int:
    return int((time.monotonic() - started) * 1000)


ACTION_EXECUTORS: dict[str, Executor] = {
    "webhook": WebhookExecutor(),
    "email": EmailExecutor(),
}


async def execute_with_retry(kind: str, config: dict[str, Any], ctx: ActionContext) -> ActionResult:
    """Run `kind`'s executor, retrying a `failed` result (or a raised
    exception) with exponential backoff. Returns the terminal result with
    `detail["attempts"]` set. Bounded — worst case is `max_attempts` runs
    plus the fixed backoff schedule."""
    executor = ACTION_EXECUTORS[kind]
    max_attempts, _ = parse_retry(config)
    result: ActionResult = ActionResult("failed", {"error": "not attempted"})
    for attempt in range(1, max_attempts + 1):
        try:
            result = await executor.execute(config, ctx)
        except Exception as exc:
            log.exception("executor %s raised for rule %s", kind, ctx.rule_id)
            result = ActionResult("failed", {"error": _truncate(str(exc))})
        if result.status == "success":
            return ActionResult("success", {**result.detail, "attempts": attempt})
        if result.detail.get("blocked"):
            return ActionResult("failed", {**result.detail, "attempts": attempt})
        if attempt < max_attempts:
            delay = _BACKOFF_SCHEDULE[min(attempt - 1, len(_BACKOFF_SCHEDULE) - 1)]
            await _sleep(delay)
    return ActionResult("failed", {**result.detail, "attempts": max_attempts})
