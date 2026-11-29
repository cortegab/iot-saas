"""Telemetry ingestion: topic parsing and the device directory cache that
resolves MQTT topic segments to real tenant/device ids without a DB round
trip on every message. Shared by the MQTT path (app/worker.py) and the HTTP
ingest fallback (app/ingestion/router.py), per CLAUDE.md §6's description of
this module as the "normalization, fork point."
"""

import json
import logging
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

import redis.asyncio as redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import settings
from app.devices import service as devices_service
from app.devices.service import DeviceDirectoryRecord
from app.ingestion.schemas import TelemetryPayload
from app.realtime import service as realtime_service

log = logging.getLogger(__name__)

TELEMETRY_STREAM = "telemetry"

# What the worker subscribes to and what its own EMQX authorization is
# restricted to (see app/ingestion/router.py's emqx_authorize). Three levels —
# {tenant}/{device}/{metric}.
TELEMETRY_TOPIC_FILTER = "+/+/+"

# The four-level ack topic {tenant}/{device}/ack/{actuator} (device -> platform,
# CLAUDE.md §4) — the worker also subscribes to this (app/worker.py) so
# app/commands/service.py can mark a command acknowledged.
ACK_TOPIC_FILTER = "+/+/ack/+"
# EMQX's own event when a client disconnects (sys_topics.sys_event_messages).
# A device that disconnects cleanly sends no Last-Will, so without this it
# stayed "Online" forever (QA 2026-11-28).
DISCONNECT_EVENT_FILTER = "$SYS/brokers/+/clients/+/disconnected"

# Reserved wire-format metric segment for the device-health snapshot topic
# {tenant}/{device}/status (CLAUDE.md §4) — same 3-segment shape as telemetry,
# so it rides the existing TELEMETRY_TOPIC_FILTER subscription; app.worker's
# handle_message branches on this before treating a message as telemetry.
# catalog/service.py rejects a tenant-authored metric key that collides with
# this (or "config") at write time.
RESERVED_METRIC_STATUS = "status"
# The platform's own 3-segment publishes to devices: the retained telemetry
# profile and over-the-air update requests (CLAUDE.md §4). The worker's
# telemetry subscription hears them too; they're not telemetry.
PLATFORM_TO_DEVICE_SEGMENTS = frozenset({"config", "ota"})

_DIRECTORY_CACHE_TTL_SECONDS = 300


@dataclass(frozen=True)
class ParsedTopic:
    tenant_slug: str
    device_slug: str
    metric: str


@dataclass(frozen=True)
class ParsedAckTopic:
    tenant_slug: str
    device_slug: str
    actuator: str


def parse_topic(topic: str) -> ParsedTopic | None:
    """Split a telemetry topic into its three segments. Returns None on
    anything else — a malformed topic is dropped, never raises (CLAUDE.md
    constraint 11).
    """
    parts = topic.split("/")
    if len(parts) != 3 or not all(parts):
        return None
    tenant_slug, device_slug, metric = parts
    return ParsedTopic(tenant_slug=tenant_slug, device_slug=device_slug, metric=metric)


def parse_ack_topic(topic: str) -> ParsedAckTopic | None:
    """Split an ack topic {tenant}/{device}/ack/{actuator}. Returns None on
    anything else — never raises.
    """
    parts = topic.split("/")
    if len(parts) != 4 or not all(parts) or parts[2] != "ack":
        return None
    tenant_slug, device_slug, _, actuator = parts
    return ParsedAckTopic(tenant_slug=tenant_slug, device_slug=device_slug, actuator=actuator)


@dataclass
class _CacheEntry:
    tenant_id: uuid.UUID
    device_id: uuid.UUID
    status: str
    cached_at: float


_directory_cache: dict[tuple[str, str], _CacheEntry] = {}


async def resolve_device_for_topic(
    session_factory: async_sessionmaker[AsyncSession],
    tenant_slug: str,
    device_slug: str,
) -> DeviceDirectoryRecord | None:
    """Resolve MQTT topic segments (tenant slug, device slug) to real ids.

    Public — both the storage path (record_telemetry_direct) and the hot path
    (app.rules.service.evaluate_and_dispatch) resolve the device exactly once
    per message, here, before either does anything else. Returns None if the
    device doesn't exist; callers also check `.status` themselves.
    """
    key = (tenant_slug, device_slug)
    cached = _directory_cache.get(key)
    if cached is not None and time.monotonic() - cached.cached_at < _DIRECTORY_CACHE_TTL_SECONDS:
        return DeviceDirectoryRecord(
            tenant_id=cached.tenant_id, device_id=cached.device_id, status=cached.status
        )

    async with session_factory() as session, session.begin():
        record = await devices_service.lookup_device_by_slug(session, tenant_slug, device_slug)

    if record is None:
        _directory_cache.pop(key, None)
        return None

    _directory_cache[key] = _CacheEntry(
        tenant_id=record.tenant_id,
        device_id=record.device_id,
        status=record.status,
        cached_at=time.monotonic(),
    )
    return record


# HTTP-ingested readings go to the worker on this channel: the API process
# has no MQTT client and holds no rule state, so the worker runs the rules for
# them (app.worker's manual_command_loop), like it does for MQTT readings.
HTTP_READING_CHANNEL = "ingest:http-reading"

# HTTP ingest limit per device, per rolling minute (the firmware's own cap is
# 20 messages/s; HTTP is the fallback path, so this is far below it).
HTTP_INGEST_PER_MINUTE = 120
_http_ingest_windows: dict[uuid.UUID, tuple[int, int]] = {}


def allow_http_reading(device_id: uuid.UUID, now: float | None = None) -> bool:
    """Fixed one-minute window per device, in this API process (there is one).
    The table only holds the current minute's devices."""
    minute = int((time.time() if now is None else now) // 60)
    window, count = _http_ingest_windows.get(device_id, (minute, 0))
    if window != minute:
        if len(_http_ingest_windows) > 10_000:
            stale = [d for d, (w, _) in _http_ingest_windows.items() if w != minute]
            for d in stale:
                del _http_ingest_windows[d]
        window, count = minute, 0
    if count >= HTTP_INGEST_PER_MINUTE:
        return False
    _http_ingest_windows[device_id] = (window, count + 1)
    return True


# A device timestamp outside this window is treated as absent (server time is
# used): before 2020, or more than a minute ahead of the server's clock (a
# reading dated in the future would sit on charts as the "latest" value).
# Boards set their clock over NTP (firmware 1.0+), so a minute is generous.
EARLIEST_DEVICE_TIMESTAMP = 1577836800  # 2020-01-01T00:00:00Z
MAX_DEVICE_CLOCK_AHEAD_SECONDS = 60


def reading_time(payload: TelemetryPayload) -> datetime:
    """The device's own timestamp when it sent one, else server receive time
    (sub-second). Computed once per reading, at arrival.

    An implausible device timestamp (an unset clock, or a huge value that
    would overflow datetime) falls back to server time: the payload is
    untrusted input (CLAUDE.md constraint 11) and must never raise here."""
    now = datetime.now(UTC)
    ts = payload.timestamp
    if ts and EARLIEST_DEVICE_TIMESTAMP <= ts <= now.timestamp() + MAX_DEVICE_CLOCK_AHEAD_SECONDS:
        return datetime.fromtimestamp(ts, tz=UTC)
    if ts:
        log.warning("ignoring implausible device timestamp %s; using server time", ts)
    return now


async def record_telemetry_direct(
    r: redis.Redis,
    tenant_id: uuid.UUID,
    device_id: uuid.UUID,
    metric: str,
    payload: TelemetryPayload,
    received_at: datetime,
) -> None:
    """Push a normalized telemetry entry onto the Redis stream. Used once the
    caller already knows exactly which device this is (topic resolved via the
    cache, or Basic-auth credentials already verified) — no lookup here.

    `received_at` (from reading_time) is the one timestamp this reading
    carries everywhere — the stored row and the live WS frame — so the
    frontend's live cache and REST reads agree on ordering. (Previously the
    frame floored to whole seconds and the writer re-stamped at flush time,
    so the UI dropped live frames as "older" than the stored row.)
    """
    await r.xadd(
        TELEMETRY_STREAM,
        {
            "tenant_id": str(tenant_id),
            "device_id": str(device_id),
            "metric": metric,
            "value": str(payload.value),
            "timestamp": str(received_at.timestamp()),
        },
        # Approximate trim keeps the stream bounded: XACK alone never deletes
        # entries, so without a cap Redis memory grows with every reading.
        maxlen=settings.telemetry_stream_maxlen,
        approximate=True,
    )
    # Live-updates side channel (Phase 4) — separate from the stream above,
    # which the batched writer drains for storage. This is a plain PUBLISH,
    # not a queue: it's fine if nobody's listening, and it never blocks or
    # slows down the storage path it sits next to.
    await realtime_service.publish_event(
        tenant_id,
        {
            "type": "telemetry",
            "device_id": str(device_id),
            "metric": metric,
            "value": payload.value,
            "time": received_at.timestamp(),
        },
    )


def clean_disconnect_device(payload: bytes) -> uuid.UUID | None:
    """The device id from an EMQX "disconnected" event when the client closed
    the connection itself (reason "normal"): the one case its Last-Will
    doesn't cover. Anything else (a dropped link sends the Last-Will; the
    worker, the simulator and malformed events) gives None."""
    try:
        event = json.loads(payload)
        if event.get("reason") != "normal":
            return None
        return uuid.UUID(str(event["username"]))
    except (ValueError, TypeError, KeyError, AttributeError):
        return None
