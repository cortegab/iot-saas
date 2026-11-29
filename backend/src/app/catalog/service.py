"""Device catalog entry CRUD.

Every function takes tenant_id explicitly — RLS enforces the tenant boundary
(CLAUDE.md §7). `get_catalog_entry` is also the existence/ownership check
`devices/service.py` reuses when a device is created against a catalog entry.
"""

import json
import math
import re
import uuid
from typing import Any, NamedTuple

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.catalog.models import DeviceCatalogEntry
from app.catalog.schemas import RESERVED_METRIC_KEYS
from app.db import add_post_commit_callback
from app.redis import redis_client
from app.shared.slug import slugify

# Signals app.health.service's staleness-threshold derivation (read by
# app.worker's health_monitor_loop) to recompute — a publish-profile edit
# reaches the hot path within seconds, not just at worker restart. Mirrors
# app.rules.service.RULES_INVALIDATE_CHANNEL.
CATALOG_INVALIDATE_CHANNEL = "catalog:invalidate"

# Requests app.worker's manual_command_loop to (re)publish the retained
# {tenant}/{device}/config topic (CLAUDE.md §4) for every device on a catalog
# entry — the API process has no MQTT client of its own (CLAUDE.md: API never
# touches MQTT), so this is a request, not a direct publish, mirroring
# app.commands.service.MANUAL_COMMAND_CHANNEL's shape for the same reason.
CONFIG_PUBLISH_CHANNEL = "catalog:config-publish"


def request_config_publish(session: AsyncSession, entry_id: uuid.UUID) -> None:
    """Requested only after this session's transaction commits (see
    db.add_post_commit_callback's docstring) — used both after a catalog
    entry's metrics change (so existing devices pick up the new publish
    profile) and after a new device is created against an entry (so the
    retained message exists before that device's first-ever connect,
    app.devices.service.create_device).
    """

    async def _publish() -> None:
        await redis_client.publish(
            CONFIG_PUBLISH_CHANNEL, json.dumps({"catalog_entry_id": str(entry_id)})
        )

    add_post_commit_callback(session, _publish)


class CatalogEntryNotFoundError(Exception):
    pass


class CatalogEntryInUseError(Exception):
    """Raised when deleting a catalog entry that devices still reference —
    devices.catalog_entry_id has no ON DELETE clause, so Postgres's default
    RESTRICT trips an IntegrityError; this translates it into a clean 409
    rather than leaking a raw FK-violation message.
    """


class DuplicateKeyError(Exception):
    """Raised when two metrics (or two actuators) in the same catalog entry
    explicitly declare the same wire `key` (case-insensitively) — an
    author-supplied collision. Refused rather than silently renamed, since
    the author set it on purpose.
    """


class ReservedMetricKeyError(Exception):
    """Raised when a metric's wire `key` collides with a reserved device-health
    topic segment (`status`/`config`, see catalog/schemas.py's
    RESERVED_METRIC_KEYS) — those 3-segment topics would otherwise be
    indistinguishable from telemetry on the wire (ingestion/service.py).
    """


class InvalidKeyError(Exception):
    """Raised when an author-supplied `key` isn't a safe MQTT topic segment —
    `/` would split the topic and `+`/`#` are MQTT wildcards (CLAUDE.md §4).
    """


class CatalogEntryDisabledError(Exception):
    """Raised when a device is created against a disabled catalog entry —
    disabled templates can't be picked for new devices (DESIGN.md §8)."""


class HardwareMappingError(Exception):
    """Raised when a hardware config's channels don't line up with the
    template's keys: a channel feeding a metric (or driving an actuator) the
    template doesn't declare, or one key fed by two bindings. The message is
    the user-facing reason."""


class RunsOnHardwareError(Exception):
    """Raised when a template that runs its own code would keep wiring: only
    templates on the generic firmware are wired (DESIGN.md §8 "Runs on")."""


# The errors a template's keys or wiring can fail with — a 400 wherever a
# template is created or edited (the catalog routes, and a device created
# with a new template).
KEY_ERRORS = (
    DuplicateKeyError,
    ReservedMetricKeyError,
    InvalidKeyError,
    HardwareMappingError,
    RunsOnHardwareError,
)


def key_error_detail(exc: Exception) -> str:
    """The user-facing reason for one of KEY_ERRORS."""
    if isinstance(exc, HardwareMappingError):
        return str(exc)
    if isinstance(exc, RunsOnHardwareError):
        return "A template that runs its own code has no wiring. Remove the wiring, or set it to run our firmware."
    if isinstance(exc, DuplicateKeyError):
        return f"Duplicate key: {exc}"
    if isinstance(exc, ReservedMetricKeyError):
        return f"'{exc}' is a reserved metric key"
    return (
        f"Key '{exc}' isn't valid. Use letters, digits, - and _ only "
        "(no spaces, / + # or a leading $), up to 64 characters."
    )


def _check_runs_on(runs_on: str, hardware: dict[str, Any] | None) -> None:
    if runs_on == "own_code" and hardware is not None:
        raise RunsOnHardwareError


def check_hardware(
    hardware: dict[str, Any] | None,
    metrics: list[dict[str, Any]],
    actuators: list[dict[str, Any]],
) -> None:
    """Every input channel feeds a declared metric, every output drives a
    declared actuator through its single `value` channel, and no key is fed
    twice — the same checks the firmware makes at boot (firmware/src/io.cpp),
    caught here at save time instead. Pins and driver params aren't checked
    here (catalog/schemas.py's HardwareBinding).
    """
    if hardware is None:
        return
    metric_keys, actuator_keys = _keys_of(metrics), _keys_of(actuators)
    fed: set[str] = set()
    for binding in hardware.get("inputs", []):
        for channel, key in binding.get("channels", {}).items():
            if key not in metric_keys:
                raise HardwareMappingError(
                    f"{binding['driver']}.{channel} feeds '{key}', which isn't a metric of this template"
                )
            if key in fed:
                raise HardwareMappingError(f"Metric '{key}' is fed by two inputs")
            fed.add(key)
    driven: set[str] = set()
    for binding in hardware.get("outputs", []):
        channels = binding.get("channels", {})
        if set(channels) != {"value"}:
            raise HardwareMappingError(
                f"Output {binding['driver']} needs exactly one channel, 'value'"
            )
        key = channels["value"]
        if key not in actuator_keys:
            raise HardwareMappingError(
                f"{binding['driver']} drives '{key}', which isn't an actuator of this template"
            )
        if key in driven:
            raise HardwareMappingError(f"Actuator '{key}' is driven by two outputs")
        driven.add(key)


# A key is one MQTT topic segment: letters, digits, `-` (the kebab-case
# convention auto-derived keys use) or `_`, up to 64 characters. That rules
# out `/` (splits the topic), `+`/`#` (wildcards), whitespace and a leading
# `$` (broker-reserved). Case is kept as authored — it must match topics on
# already-flashed devices (CLAUDE.md §4). Keys already stored on an entry are
# grandfathered so older templates stay editable.
KEY_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


def _normalize_keyed_items(
    items: list[dict[str, Any]], *, fallback_prefix: str
) -> list[dict[str, Any]]:
    """Fill in a blank `key` from a slugified `name`, and make sure every key
    in the list is unique (case-insensitively — `key` is the MQTT topic
    segment / wire identifier, and "Temperature" vs "temperature" colliding
    is exactly the bug this normalization exists to prevent, see CLAUDE.md
    §4's device contract). An explicit author-supplied collision is a hard
    error; an auto-derived collision is silently disambiguated with a
    numeric suffix, the same pattern devices/tenants use for slug collisions.
    """
    seen_explicit: set[str] = set()
    for item in items:
        key = item.get("key")
        if key:
            lowered = key.strip().lower()
            if lowered in seen_explicit:
                raise DuplicateKeyError(key)
            seen_explicit.add(lowered)

    used = set(seen_explicit)
    normalized: list[dict[str, Any]] = []
    for i, raw_item in enumerate(items):
        item = dict(raw_item)
        key = item.get("key")
        if not key:
            base = slugify(item.get("name") or "", fallback=f"{fallback_prefix}-{i + 1}")[:60]
            candidate = base
            suffix = 1
            while candidate.lower() in used:
                suffix += 1
                candidate = f"{base}-{suffix}"
            item["key"] = candidate
            used.add(candidate.lower())
        normalized.append(item)
    return normalized


def _keys_of(items: list[dict[str, Any]]) -> frozenset[str]:
    return frozenset(k for k in (i.get("key") for i in items) if isinstance(k, str) and k)


def _check_key_formats(items: list[dict[str, Any]], existing_keys: frozenset[str]) -> None:
    for item in items:
        key = item.get("key")
        if isinstance(key, str) and key not in existing_keys and not KEY_PATTERN.match(key):
            raise InvalidKeyError(key)


def _normalize_metrics(
    metrics: list[dict[str, Any]], existing_keys: frozenset[str] = frozenset()
) -> list[dict[str, Any]]:
    normalized = _normalize_keyed_items(metrics, fallback_prefix="metric")
    for item in normalized:
        key = item.get("key")
        if isinstance(key, str) and key.strip().lower() in RESERVED_METRIC_KEYS:
            raise ReservedMetricKeyError(key)
    _check_key_formats(normalized, existing_keys)
    return normalized


def _normalize_actuators(
    actuators: list[dict[str, Any]], existing_keys: frozenset[str] = frozenset()
) -> list[dict[str, Any]]:
    # Actuator keys live under .../cmd|state|ack/{key} (4 segments), so they
    # can't collide with the reserved 3-segment status/config topics.
    normalized = _normalize_keyed_items(actuators, fallback_prefix="actuator")
    _check_key_formats(normalized, existing_keys)
    return normalized


def _publish_invalidation(session: AsyncSession) -> None:
    """Publish the staleness-threshold reload signal only after this
    session's transaction commits — see db.add_post_commit_callback's
    docstring. app.health.service does a full recompute on any message, so
    the payload is just a marker (mirrors app.rules.service's own
    _publish_invalidation).
    """

    async def _publish() -> None:
        await redis_client.publish(CATALOG_INVALIDATE_CHANNEL, "reload")

    add_post_commit_callback(session, _publish)


async def create_catalog_entry(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    name: str,
    metrics: list[dict[str, Any]],
    actuators: list[dict[str, Any]],
    is_legacy: bool = False,
    hardware: dict[str, Any] | None = None,
    runs_on: str | None = None,
) -> DeviceCatalogEntry:
    normalized_metrics = _normalize_metrics(metrics)
    normalized_actuators = _normalize_actuators(actuators)
    check_hardware(hardware, normalized_metrics, normalized_actuators)
    runs_on = runs_on or ("generic_firmware" if hardware is not None else "own_code")
    _check_runs_on(runs_on, hardware)
    entry = DeviceCatalogEntry(
        tenant_id=tenant_id,
        name=name,
        metrics=normalized_metrics,
        actuators=normalized_actuators,
        hardware=hardware,
        runs_on=runs_on,
        is_legacy=is_legacy,
    )
    session.add(entry)
    await session.flush()
    _publish_invalidation(session)
    request_config_publish(session, entry.id)
    return entry


async def list_catalog_entries(
    session: AsyncSession, tenant_id: uuid.UUID
) -> list[DeviceCatalogEntry]:
    result = await session.execute(
        select(DeviceCatalogEntry)
        .where(DeviceCatalogEntry.tenant_id == tenant_id)
        .order_by(DeviceCatalogEntry.created_at)
    )
    return list(result.scalars().all())


async def count_catalog_entries(
    session: AsyncSession, tenant_id: uuid.UUID, *, include_legacy: bool = True
) -> int:
    """`include_legacy=False` leaves out the "Legacy / Uncategorized" entry
    every workspace is created with: it isn't a template anyone made."""
    query = (
        select(func.count())
        .select_from(DeviceCatalogEntry)
        .where(DeviceCatalogEntry.tenant_id == tenant_id)
    )
    if not include_legacy:
        query = query.where(DeviceCatalogEntry.is_legacy.is_(False))
    return await session.scalar(query) or 0


async def get_catalog_entry(
    session: AsyncSession, tenant_id: uuid.UUID, entry_id: uuid.UUID
) -> DeviceCatalogEntry:
    result = await session.execute(
        select(DeviceCatalogEntry).where(
            DeviceCatalogEntry.tenant_id == tenant_id, DeviceCatalogEntry.id == entry_id
        )
    )
    entry = result.scalar_one_or_none()
    if entry is None:
        raise CatalogEntryNotFoundError
    return entry


async def actuator_keys(
    session: AsyncSession, tenant_id: uuid.UUID, entry_id: uuid.UUID
) -> frozenset[str]:
    """The wire keys of a template's actuators: the only names a command to a
    device on this template may carry."""
    entry = await get_catalog_entry(session, tenant_id, entry_id)
    return _keys_of(list(entry.actuators or []))


def actuator_value_problem(actuator: dict[str, Any], value: object) -> str | None:
    """Why `value` can't be sent to this actuator, or None when it can.
    The one check for manual commands and rule actions (scenes run rule
    actions): the value's type must match the actuator's value_type, and an
    actuator with allowed_values only takes one of them. Range limits come
    from the wiring and are the firmware's to enforce."""
    vtype = actuator.get("value_type", "bool")
    allowed = actuator.get("allowed_values")
    if vtype == "bool" and not isinstance(value, bool):
        return "expects on or off (true or false)"
    if vtype == "float" and (
        isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value)
    ):
        return "expects a number"
    if vtype == "string" and not isinstance(value, str):
        return "expects text"
    if allowed and value not in allowed:
        shown = ", ".join(str(v) for v in allowed)
        return f"takes only one of: {shown}"
    return None


async def actuator_definitions(
    session: AsyncSession, tenant_id: uuid.UUID, entry_id: uuid.UUID
) -> dict[str, dict[str, Any]]:
    """A template's actuators by wire key."""
    entry = await get_catalog_entry(session, tenant_id, entry_id)
    return {
        a["key"]: a for a in (entry.actuators or []) if isinstance(a.get("key"), str) and a["key"]
    }


async def update_catalog_entry(
    session: AsyncSession,
    entry: DeviceCatalogEntry,
    name: str | None,
    metrics: list[dict[str, Any]] | None,
    actuators: list[dict[str, Any]] | None,
    entry_status: str | None,
    hardware: dict[str, Any] | None = None,
    hardware_set: bool = False,
    runs_on: str | None = None,
) -> DeviceCatalogEntry:
    before_metrics, before_actuators = list(entry.metrics), list(entry.actuators)
    new_metrics = (
        _normalize_metrics(metrics, _keys_of(entry.metrics))
        if metrics is not None
        else entry.metrics
    )
    new_actuators = (
        _normalize_actuators(actuators, _keys_of(entry.actuators))
        if actuators is not None
        else entry.actuators
    )
    # Checked before anything is assigned: removing a key the stored wiring
    # still feeds fails the whole update, so the wiring is fixed in the same
    # save rather than left pointing at nothing.
    new_hardware = hardware if hardware_set else entry.hardware
    check_hardware(new_hardware, new_metrics, new_actuators)
    _check_runs_on(runs_on or entry.runs_on, new_hardware)
    if metrics is not None or actuators is not None:
        await _check_device_hardware(session, entry, new_metrics, new_actuators)

    if name is not None:
        entry.name = name
    if metrics is not None:
        entry.metrics = new_metrics
        _publish_invalidation(session)
        request_config_publish(session, entry.id)
    if actuators is not None:
        entry.actuators = new_actuators
    if hardware_set:
        entry.hardware = hardware
    if runs_on is not None:
        entry.runs_on = runs_on
    if entry_status is not None:
        entry.status = entry_status
    if entry.metrics != before_metrics or entry.actuators != before_actuators:
        await _notify_template_changed(session, entry, before_metrics, before_actuators)
    return entry


def _changed_count(before: list[dict[str, Any]], after: list[dict[str, Any]]) -> int:
    """Keys added, removed or edited between two metric/actuator lists."""
    old = {m.get("key"): m for m in before}
    new = {m.get("key"): m for m in after}
    return sum(1 for k in old.keys() | new.keys() if old.get(k) != new.get(k))


async def _check_device_hardware(
    session: AsyncSession,
    entry: DeviceCatalogEntry,
    metrics: list[dict[str, Any]],
    actuators: list[dict[str, Any]],
) -> None:
    """A device with its own wiring is checked against the template's keys
    too: removing a key that wiring still feeds fails the update, rather
    than leaving a device whose next Install the firmware rejects at boot."""
    # Local imports: devices.service imports this module (create_device).
    from app.devices import service as devices_service

    for name, hardware in await devices_service.list_own_hardware_for_catalog_entry(
        session, entry.tenant_id, entry.id
    ):
        try:
            check_hardware(hardware, metrics, actuators)
        except HardwareMappingError as exc:
            raise HardwareMappingError(
                f"{name} has its own wiring, and it no longer fits: {exc}. "
                "Fix that device's wiring or reset it to the template's first."
            ) from exc


async def _notify_template_changed(
    session: AsyncSession,
    entry: DeviceCatalogEntry,
    before_metrics: list[dict[str, Any]],
    before_actuators: list[dict[str, Any]],
) -> None:
    """An info row in the feed: what changed and how many devices it reaches
    (DESIGN.md §8). Renames and status flips don't reach devices, so they
    don't notify."""
    # Local imports: devices.service imports this module (create_device).
    from app.devices import service as devices_service
    from app.notifications import service as notifications_service

    metrics = _changed_count(before_metrics, list(entry.metrics))
    actuators = _changed_count(before_actuators, list(entry.actuators))
    parts = [
        f"{n} {noun}{'' if n == 1 else 's'}"
        for n, noun in ((metrics, "metric"), (actuators, "actuator"))
        if n
    ]
    devices = len(
        await devices_service.list_device_ids_for_catalog_entry(session, entry.tenant_id, entry.id)
    )
    reach = (
        f"{devices} device{'' if devices == 1 else 's'} received the new profile."
        if metrics and devices
        else f"Used by {devices} device{'' if devices == 1 else 's'}."
    )
    await notifications_service.add_notification(
        session,
        entry.tenant_id,
        f"{entry.name} updated",
        severity="info",
        kind="template_changed",
        detail=f"Changed {' and '.join(parts)}. {reach}",
        catalog_entry_id=entry.id,
    )


class KeyUsage(NamedTuple):
    rules: int
    widgets: int


class CatalogUsage(NamedTuple):
    devices: int
    metrics: dict[str, KeyUsage]
    actuators: dict[str, KeyUsage]


async def keys_in_use_that_would_go(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    entry: DeviceCatalogEntry,
    metrics: list[dict[str, Any]] | None,
    actuators: list[dict[str, Any]] | None,
) -> list[str]:
    """Saved metric/actuator keys that an update renames or removes while a
    rule or a dashboard widget still uses them (QA 2026-11-28: the API saved
    such a rename and silently orphaned 15 rules; only the web warned)."""
    usage = await get_catalog_usage(session, tenant_id, entry)
    gone: list[str] = []
    for items, saved, normalize, used in (
        (metrics, entry.metrics, _normalize_metrics, usage.metrics),
        (actuators, entry.actuators, _normalize_actuators, usage.actuators),
    ):
        if items is None:
            continue
        before = _keys_of(list(saved or []))
        after = _keys_of(normalize(items, before))
        for key in sorted(before - after):
            u = used.get(key)
            if u is not None and (u.rules or u.widgets):
                gone.append(key)
    return gone


async def get_catalog_usage(
    session: AsyncSession, tenant_id: uuid.UUID, entry: DeviceCatalogEntry
) -> CatalogUsage:
    """Per-key usage across the devices built from this entry: how many rules
    read each metric / command each actuator, and how many dashboard widgets
    show them (DESIGN.md §7 rename warnings, §13). Read-only; never on the
    hot path.
    """
    # Local imports: devices.service imports this module (create_device).
    from app.dashboards import service as dashboards_service
    from app.devices import service as devices_service
    from app.rules import service as rules_service

    device_ids = await devices_service.list_device_ids_for_catalog_entry(
        session, tenant_id, entry.id
    )
    rule_metrics, rule_actuators = await rules_service.count_key_usage(
        session, tenant_id, device_ids
    )
    widget_metrics, actuator_widgets = await dashboards_service.count_widget_usage(
        session, tenant_id, device_ids
    )
    metric_keys = [k for k in (m.get("key") for m in entry.metrics) if isinstance(k, str)]
    actuator_keys = [k for k in (a.get("key") for a in entry.actuators) if isinstance(k, str)]
    return CatalogUsage(
        devices=len(device_ids),
        metrics={
            k: KeyUsage(rules=rule_metrics[k], widgets=widget_metrics[k]) for k in metric_keys
        },
        # An actuator-control widget shows every actuator of its device.
        actuators={
            k: KeyUsage(rules=rule_actuators[k], widgets=actuator_widgets) for k in actuator_keys
        },
    )


class CatalogConfigDeviceRow(NamedTuple):
    """One active device on a catalog entry, plus what app.worker needs to
    publish a retained {tenant}/{device}/config message to it — resolved via
    the list_devices_for_catalog_entry SECURITY DEFINER function since the
    worker (unlike an API request) has no tenant context of its own.
    """

    device_id: uuid.UUID
    tenant_slug: str
    device_slug: str
    metrics: list[dict[str, Any]]


async def list_devices_for_config_publish(
    factory: async_sessionmaker[AsyncSession], entry_id: uuid.UUID
) -> list[CatalogConfigDeviceRow]:
    async with factory() as session:
        result = await session.execute(
            text(
                "SELECT device_id, tenant_slug, device_slug, metrics "
                "FROM list_devices_for_catalog_entry(:entry_id)"
            ),
            {"entry_id": str(entry_id)},
        )
        return [CatalogConfigDeviceRow(**row) for row in result.mappings().all()]


async def delete_catalog_entry(
    session: AsyncSession, tenant_id: uuid.UUID, entry_id: uuid.UUID
) -> None:
    entry = await get_catalog_entry(session, tenant_id, entry_id)
    await session.delete(entry)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise CatalogEntryInUseError from exc
