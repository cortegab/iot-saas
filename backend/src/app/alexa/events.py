"""Alexa ChangeReports (docs/plans/alexa-voice-ai.md, PR 3).

- AcceptGrant (API, during linking): trade Amazon's grant code for
  event-gateway tokens and keep them with the account link.
- alexa_events_loop (worker): when a device acknowledges a command, tell
  Alexa the actuator's new state, so the Alexa app shows a change made by a
  rule or the dashboard. Commands Alexa itself sent are skipped: Alexa
  already has that state from our Response.

Off (and the loop idles) until ALEXA_LWA_CLIENT_ID/SECRET are set. Never on
the hot path: this reacts to acks, after the command has gone out.
"""

import asyncio
import json
import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import redis.asyncio as redis
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.alexa import service as alexa_service
from app.alexa.models import AlexaEventToken
from app.commands import service as commands_service
from app.config import settings
from app.db import set_tenant_context
from app.oauth import service as oauth_service
from app.realtime.service import REALTIME_CHANNEL_PREFIX
from app.redis import redis_client
from app.voice import service as voice

log = logging.getLogger(__name__)

LWA_TOKEN_URL = "https://api.amazon.com/auth/o2/token"
RECONNECT_SECONDS = 5
MAX_IN_FLIGHT = 8
_REFRESH_MARGIN = timedelta(seconds=60)

Json = dict[str, Any]


class AcceptGrantError(Exception):
    pass


async def _lwa(http: httpx.AsyncClient, form: dict[str, str]) -> Json:
    resp = await http.post(
        LWA_TOKEN_URL,
        data={
            **form,
            "client_id": settings.alexa_lwa_client_id,
            "client_secret": settings.alexa_lwa_client_secret.get_secret_value(),
        },
    )
    if resp.status_code != 200:
        raise AcceptGrantError(f"Login with Amazon answered {resp.status_code}")
    body: Json = resp.json()
    if not body.get("access_token") or not body.get("refresh_token"):
        raise AcceptGrantError("Login with Amazon sent no tokens")
    return body


def _expiry(body: Json) -> datetime:
    seconds = body.get("expires_in")
    return datetime.now(UTC) + timedelta(seconds=int(seconds) if seconds else 3600)


async def accept_grant(
    session: AsyncSession,
    http: httpx.AsyncClient,
    tenant_id: uuid.UUID,
    grant_id: uuid.UUID,
    code: str,
) -> None:
    """Store event-gateway tokens for one account link (RLS context is the
    linked workspace's). Does nothing while ChangeReports are off."""
    if not settings.alexa_events_enabled:
        return
    body = await _lwa(http, {"grant_type": "authorization_code", "code": code})
    await session.execute(delete(AlexaEventToken).where(AlexaEventToken.grant_id == grant_id))
    session.add(
        AlexaEventToken(
            tenant_id=tenant_id,
            grant_id=grant_id,
            access_token=body["access_token"],
            refresh_token=body["refresh_token"],
            expires_at=_expiry(body),
        )
    )
    await session.flush()


async def handle_accept_grant(
    session: AsyncSession, tenant_id: uuid.UUID, grant_id: uuid.UUID, directive: Json
) -> Json:
    """Alexa.Authorization AcceptGrant → AcceptGrant.Response, or
    ACCEPT_GRANT_FAILED (Alexa then tells the person linking didn't work)."""
    payload = directive.get("payload") or {}
    code = (payload.get("grant") or {}).get("code")
    if not isinstance(code, str) or not code:
        return alexa_service.accept_grant_error("No grant code.")
    try:
        async with httpx.AsyncClient(timeout=5) as http:
            await accept_grant(session, http, tenant_id, grant_id, code)
    except (httpx.HTTPError, AcceptGrantError) as exc:
        log.warning("alexa accept grant for tenant %s failed: %s", tenant_id, exc)
        return alexa_service.accept_grant_error("Couldn't get Alexa event permission.")
    return alexa_service.accept_grant_response()


def change_report(endpoint_id: str, token: str, prop: Json, cause: str, online: bool) -> Json:
    return {
        "event": {
            "header": {
                "namespace": "Alexa",
                "name": "ChangeReport",
                "messageId": str(uuid.uuid4()),
                "payloadVersion": "3",
            },
            "endpoint": {
                "scope": {"type": "BearerToken", "token": token},
                "endpointId": endpoint_id,
            },
            "payload": {"change": {"cause": {"type": cause}, "properties": [prop]}},
        },
        "context": {"properties": [alexa_service.connectivity_property(online)]},
    }


async def _fresh_token(
    session: AsyncSession, http: httpx.AsyncClient, row: AlexaEventToken, force: bool = False
) -> str:
    if not force and row.expires_at - _REFRESH_MARGIN > datetime.now(UTC):
        return row.access_token
    body = await _lwa(http, {"grant_type": "refresh_token", "refresh_token": row.refresh_token})
    row.access_token = body["access_token"]
    row.refresh_token = body["refresh_token"]
    row.expires_at = _expiry(body)
    await session.flush()
    return row.access_token


async def _send(
    session: AsyncSession, http: httpx.AsyncClient, row: AlexaEventToken, build: Any
) -> None:
    token = await _fresh_token(session, http, row)
    for attempt in range(2):
        resp = await http.post(
            settings.alexa_event_gateway_url,
            json=build(token),
            headers={"Authorization": f"Bearer {token}"},
        )
        if resp.status_code == 401 and attempt == 0:
            token = await _fresh_token(session, http, row, force=True)
            continue
        if resp.status_code == 403:
            # The person disabled the skill or revoked the permission.
            await session.delete(row)
            await session.flush()
        elif resp.status_code >= 300:
            log.warning("alexa change report answered %s", resp.status_code)
        return


async def report_ack(
    factory: async_sessionmaker[AsyncSession],
    http: httpx.AsyncClient,
    tenant_id: uuid.UUID,
    command_id: uuid.UUID,
) -> int:
    """Send a ChangeReport for one acknowledged command to every Alexa link
    in its workspace. Returns how many links it was sent to."""
    async with factory() as session, session.begin():
        # A system process acting on its own event (like the worker's
        # command rows): the tenant id came from our own ack record.
        await set_tenant_context(session, tenant_id)
        command = await commands_service.get_command(session, tenant_id, command_id)
        if command is None or command.source == alexa_service.SOURCE:
            return 0
        grants = await oauth_service.active_grant_ids(session, tenant_id, "alexa")
        if not grants:
            return 0
        rows = list(
            (
                await session.execute(
                    select(AlexaEventToken).where(
                        AlexaEventToken.tenant_id == tenant_id,
                        AlexaEventToken.grant_id.in_(grants),
                    )
                )
            )
            .scalars()
            .all()
        )
        if not rows:
            return 0
        actuator = await voice.actuator_for(session, tenant_id, command.device_id, command.actuator)
        if actuator is None:
            return 0
        prop = alexa_service.actuator_property(actuator, command.value)
        if prop is None:
            return 0
        cause = "RULE_TRIGGER" if command.rule_id else "APP_INTERACTION"
        endpoint_id = f"{command.device_id}:{actuator.key}"

        def build(token: str) -> Json:
            return change_report(endpoint_id, token, prop, cause, online=True)

        for row in rows:
            try:
                await _send(session, http, row, build)
            except (httpx.HTTPError, AcceptGrantError) as exc:
                log.warning("alexa change report for tenant %s failed: %s", tenant_id, exc)
        return len(rows)


def _parse(message: dict[str, Any]) -> tuple[uuid.UUID, uuid.UUID] | None:
    try:
        event = json.loads(message["data"])
        if event.get("type") != "command_ack":
            return None
        channel = str(message["channel"])
        tenant_id = uuid.UUID(channel.removeprefix(REALTIME_CHANNEL_PREFIX))
        return tenant_id, uuid.UUID(event["command_id"])
    except (KeyError, TypeError, ValueError):
        return None


async def alexa_events_loop(factory: async_sessionmaker[AsyncSession]) -> None:
    # Off stays off without returning (the supervisor would restart it).
    if not settings.alexa_events_enabled:
        log.info("alexa change reports off: ALEXA_LWA_CLIENT_ID/SECRET aren't set")
        await asyncio.Event().wait()
    log.info("alexa change reports on")
    limit = asyncio.Semaphore(MAX_IN_FLIGHT)
    tasks: set[asyncio.Task[None]] = set()

    async def _run(http: httpx.AsyncClient, tenant_id: uuid.UUID, command_id: uuid.UUID) -> None:
        async with limit:
            try:
                await report_ack(factory, http, tenant_id, command_id)
            except Exception:
                log.exception("alexa change report for command %s failed", command_id)

    async with httpx.AsyncClient(timeout=10) as http:
        while True:
            try:
                async with redis_client.pubsub() as pubsub:
                    await pubsub.psubscribe(f"{REALTIME_CHANNEL_PREFIX}*")
                    async for message in pubsub.listen():
                        if message["type"] != "pmessage":
                            continue
                        parsed = _parse(message)
                        if parsed is None:
                            continue
                        task = asyncio.create_task(_run(http, *parsed))
                        tasks.add(task)
                        task.add_done_callback(tasks.discard)
            except redis.RedisError as exc:
                log.warning(
                    "alexa events: realtime channel error (%s); reconnecting in %ss",
                    exc,
                    RECONNECT_SECONDS,
                )
                await asyncio.sleep(RECONNECT_SECONDS)
