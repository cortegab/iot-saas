"""Device CRUD and credential generation.

MQTT username = device.id (globally unique — required so EMQX's HTTP auth
callback can resolve a device from a bare username with no tenant context);
password = random secret, argon2id-hashed via auth.service.hash_secret, shown
once at creation/rotation and never retrievable afterward.
"""

import logging
import secrets
import time
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any, NamedTuple

from sqlalchemy import func, select, text, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.auth import service as auth_service
from app.catalog import service as catalog_service
from app.config import settings
from app.db import add_post_commit_callback, set_tenant_context
from app.devices import broker
from app.devices.models import Device, DeviceStatus
from app.devices.schemas import ConnectionState
from app.shared.slug import slugify
from app.zones import service as zones_service

log = logging.getLogger(__name__)

# Simulated devices per workspace (ease-of-use plan B4): enough to try a
# loop, few enough that the worker's made-up traffic stays negligible.
MAX_SIMULATED_DEVICES = 3


class SimulatedDeviceLimitError(Exception):
    pass


class DeviceNotFoundError(Exception):
    pass


class DeviceAuthRecord(NamedTuple):
    """What credential verification needs, resolved by device id alone — used
    when no tenant context exists yet (EMQX auth/authz, the HTTP ingest
    fallback). Backed by a SECURITY DEFINER function (see the
    add_device_auth_lookup_functions migration): the one narrow, auditable
    exception to devices' RLS. Everything else about `devices` stays exactly
    as RLS-protected as it was in d6309384a7aa_create_devices_table.py.
    """

    tenant_id: uuid.UUID
    tenant_slug: str
    device_slug: str
    token_hash: str
    status: str


class DeviceDirectoryRecord(NamedTuple):
    """What topic-based resolution needs — (tenant_slug, device_slug), as
    carried in an MQTT topic, resolved to real ids. Same SECURITY DEFINER
    escape hatch as DeviceAuthRecord, scoped to a different lookup key.
    """

    tenant_id: uuid.UUID
    device_id: uuid.UUID
    status: str


async def _unique_slug(session: AsyncSession, tenant_id: uuid.UUID, name: str) -> str:
    base = slugify(name, fallback="device")
    slug = base
    suffix = 1
    while (
        await session.execute(
            select(Device.id).where(Device.tenant_id == tenant_id, Device.slug == slug)
        )
    ).scalar_one_or_none() is not None:
        suffix += 1
        slug = f"{base}-{suffix}"
    return slug


def _generate_credential_secret() -> str:
    return secrets.token_urlsafe(32)


async def create_device(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    name: str,
    catalog_entry_id: uuid.UUID,
    zone_id: uuid.UUID | None = None,
    simulated: bool = False,
) -> tuple[Device, str]:
    """Create a device and return it with its one-time-shown credential secret.

    A simulated device gets a credential too (a real board can take over
    later); raises SimulatedDeviceLimitError past MAX_SIMULATED_DEVICES.

    Raises catalog_service.CatalogEntryNotFoundError if catalog_entry_id
    doesn't belong to this tenant — same existence+ownership check the
    catalog module's own routes use, reused here rather than duplicated.
    """
    entry = await catalog_service.get_catalog_entry(session, tenant_id, catalog_entry_id)
    # Disabled templates can't be picked for new devices (DESIGN.md §8).
    if entry.status == "disabled":
        raise catalog_service.CatalogEntryDisabledError
    if zone_id is not None:
        await zones_service.get_zone(session, tenant_id, zone_id)
    if simulated and await count_simulated_devices(session, tenant_id) >= MAX_SIMULATED_DEVICES:
        raise SimulatedDeviceLimitError

    slug = await _unique_slug(session, tenant_id, name)
    secret = _generate_credential_secret()
    device = Device(
        tenant_id=tenant_id,
        name=name,
        slug=slug,
        catalog_entry_id=catalog_entry_id,
        zone_id=zone_id,
        token_hash=auth_service.hash_secret(secret),
        credential_rotated_at=datetime.now(UTC),
        status=DeviceStatus.ACTIVE.value,
        simulated=simulated,
    )
    session.add(device)
    await session.flush()
    # So the retained {tenant}/{device}/config message already exists before
    # this device's first-ever connect (CLAUDE.md §4) — not a side effect of
    # its first message, which would be too late.
    catalog_service.request_config_publish(session, catalog_entry_id)
    return device, secret


async def list_devices(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    *,
    limit: int | None = None,
    offset: int = 0,
) -> list[Device]:
    """Every device, or one page of them (by name) when `limit` is given."""
    query = select(Device).where(Device.tenant_id == tenant_id)
    if limit is not None:
        query = query.order_by(Device.name, Device.id).limit(limit).offset(offset)
    result = await session.execute(query)
    return list(result.scalars().all())


async def count_devices(session: AsyncSession, tenant_id: uuid.UUID) -> int:
    """How many devices the tenant has (the sidebar count), without loading them."""
    return (
        await session.scalar(
            select(func.count()).select_from(Device).where(Device.tenant_id == tenant_id)
        )
        or 0
    )


def is_active(device: Device) -> bool:
    """Not disabled: commands and voice platforms only reach active devices."""
    return device.status == DeviceStatus.ACTIVE.value


def connection_state(device: Device) -> ConnectionState:
    """Online, offline or never connected. last_status_online is push-driven
    (a retained status message or its Last-Will) and authoritative when
    present: an LWT firing "offline" means offline right now, independent of
    elapsed time. Devices that have never sent a status message (older
    firmware, permanently) fall back to the last_seen_at heuristic."""
    if device.last_status_online is not None:
        return "online" if device.last_status_online else "offline"
    if device.last_seen_at is None:
        return "never_connected"
    offline_after = timedelta(seconds=settings.device_offline_after_seconds)
    return "online" if datetime.now(UTC) - device.last_seen_at <= offline_after else "offline"


async def count_offline(session: AsyncSession, tenant_id: uuid.UUID) -> int:
    """Enabled devices that connected before and are offline now (never
    connected isn't offline; it's waiting)."""
    devices = await list_devices(session, tenant_id)
    return sum(
        1
        for d in devices
        if d.status == DeviceStatus.ACTIVE.value and connection_state(d) == "offline"
    )


async def first_seen_device(session: AsyncSession, tenant_id: uuid.UUID) -> Device | None:
    """A device that has sent something (the Get started "connected" step),
    the most recently heard first; None while no device ever has."""
    result = await session.execute(
        select(Device)
        .where(Device.tenant_id == tenant_id, Device.last_seen_at.is_not(None))
        .order_by(Device.last_seen_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def count_devices_by_catalog_entry(
    session: AsyncSession, tenant_id: uuid.UUID
) -> dict[uuid.UUID, int]:
    """Per-catalog-entry device counts, for the Device Types list's "Devices"
    column — one query rather than N, since a tenant can have many types."""
    result = await session.execute(
        select(Device.catalog_entry_id, func.count(Device.id))
        .where(Device.tenant_id == tenant_id)
        .group_by(Device.catalog_entry_id)
    )
    return {catalog_entry_id: count for catalog_entry_id, count in result.all()}


async def count_devices_by_zone(
    session: AsyncSession, tenant_id: uuid.UUID
) -> dict[uuid.UUID, int]:
    result = await session.execute(
        select(Device.zone_id, func.count(Device.id))
        .where(Device.tenant_id == tenant_id, Device.zone_id.is_not(None))
        .group_by(Device.zone_id)
    )
    return {zone_id: count for zone_id, count in result.all()}


async def create_device_with_template(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    name: str,
    template_name: str,
    metrics: list[dict[str, Any]],
    actuators: list[dict[str, Any]],
    hardware: dict[str, Any] | None,
    zone_id: uuid.UUID | None = None,
    runs_on: str | None = None,
    simulated: bool = False,
) -> tuple[Device, str]:
    """A new template and its first device, in this session's transaction:
    if either fails, neither exists. Raises catalog_service.KEY_ERRORS for a
    bad template, as creating one alone does."""
    entry = await catalog_service.create_catalog_entry(
        session, tenant_id, template_name, metrics, actuators, hardware=hardware, runs_on=runs_on
    )
    await session.flush()
    return await create_device(
        session, tenant_id, name, entry.id, zone_id=zone_id, simulated=simulated
    )


async def count_simulated_devices(session: AsyncSession, tenant_id: uuid.UUID) -> int:
    result = await session.execute(
        select(func.count())
        .select_from(Device)
        .where(Device.tenant_id == tenant_id, Device.simulated.is_(True))
    )
    return int(result.scalar_one())


class SimulatedDeviceRow(NamedTuple):
    tenant_id: uuid.UUID
    tenant_slug: str
    device_id: uuid.UUID
    device_slug: str
    metrics: list[dict[str, Any]]
    actuators: list[dict[str, Any]]


async def is_simulated_device(session: AsyncSession, tenant_slug: str, device_slug: str) -> bool:
    """Whether {tenant}/{device} is an active simulated device: the EMQX
    authorize callback's check for the simulator's MQTT identity."""
    result = await session.execute(
        text("SELECT 1 FROM list_simulated_devices() WHERE tenant_slug = :t AND device_slug = :d"),
        {"t": tenant_slug, "d": device_slug},
    )
    return result.first() is not None


async def list_simulated_devices(
    factory: async_sessionmaker[AsyncSession],
) -> list[SimulatedDeviceRow]:
    """Every active simulated device in every workspace, for the worker's
    simulator (app.devices.simulator). Through the list_simulated_devices
    SECURITY DEFINER function: the worker has no single tenant context."""
    async with factory() as session:
        result = await session.execute(text("SELECT * FROM list_simulated_devices()"))
        return [
            SimulatedDeviceRow(
                tenant_id=r["tenant_id"],
                tenant_slug=r["tenant_slug"],
                device_id=r["device_id"],
                device_slug=r["device_slug"],
                metrics=list(r["metrics"] or []),
                actuators=list(r["actuators"] or []),
            )
            for r in result.mappings().all()
        ]


async def list_device_ids_for_catalog_entry(
    session: AsyncSession, tenant_id: uuid.UUID, catalog_entry_id: uuid.UUID
) -> list[uuid.UUID]:
    result = await session.execute(
        select(Device.id).where(
            Device.tenant_id == tenant_id, Device.catalog_entry_id == catalog_entry_id
        )
    )
    return list(result.scalars().all())


async def list_own_hardware_for_catalog_entry(
    session: AsyncSession, tenant_id: uuid.UUID, catalog_entry_id: uuid.UUID
) -> list[tuple[str, dict[str, Any]]]:
    """(name, wiring) of each device on this entry that has its own wiring —
    what a template edit must still line up with (catalog_service.check_hardware)."""
    result = await session.execute(
        select(Device.name, Device.hardware)
        .where(
            Device.tenant_id == tenant_id,
            Device.catalog_entry_id == catalog_entry_id,
            Device.hardware.is_not(None),
        )
        .order_by(Device.name)
    )
    return [(name, hardware) for name, hardware in result.tuples().all() if hardware is not None]


async def get_device(session: AsyncSession, tenant_id: uuid.UUID, device_id: uuid.UUID) -> Device:
    result = await session.execute(
        select(Device).where(Device.tenant_id == tenant_id, Device.id == device_id)
    )
    device = result.scalar_one_or_none()
    if device is None:
        raise DeviceNotFoundError
    return device


async def update_device(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    device_id: uuid.UUID,
    name: str | None,
    device_status: DeviceStatus | None,
    zone_id: uuid.UUID | None = None,
    zone_set: bool = False,
    hardware: dict[str, Any] | None = None,
    hardware_set: bool = False,
    stop_simulating: bool = False,
    muted_until: datetime | None = None,
    muted_set: bool = False,
    notify_back_online: bool | None = None,
) -> Device:
    """Raises catalog_service.HardwareMappingError if `hardware` feeds a key
    the device's template doesn't declare."""
    device = await get_device(session, tenant_id, device_id)
    if hardware_set and hardware is not None:
        entry = await catalog_service.get_catalog_entry(session, tenant_id, device.catalog_entry_id)
        catalog_service.check_hardware(hardware, entry.metrics, entry.actuators)
    if name is not None:
        device.name = name
    if device_status is not None:
        if device_status.value != device.status:
            _after_credential_change(session, device.id)
        device.status = device_status.value
    if zone_set:
        if zone_id is not None:
            await zones_service.get_zone(session, tenant_id, zone_id)
        device.zone_id = zone_id
    if hardware_set:
        device.hardware = hardware
    if stop_simulating:
        device.simulated = False
    if muted_set:
        device.alerts_muted_until = muted_until
    if notify_back_online is not None:
        device.notify_back_online = notify_back_online
    await session.flush()
    return device


async def delete_device(session: AsyncSession, tenant_id: uuid.UUID, device_id: uuid.UUID) -> None:
    device = await get_device(session, tenant_id, device_id)
    await session.delete(device)
    await session.flush()
    _after_credential_change(session, device_id)


async def rotate_credential(
    session: AsyncSession, tenant_id: uuid.UUID, device_id: uuid.UUID
) -> tuple[Device, str]:
    """Regenerate and overwrite the device's credential, invalidating the
    previous one immediately.
    """
    device = await get_device(session, tenant_id, device_id)
    secret = _generate_credential_secret()
    device.token_hash = auth_service.hash_secret(secret)
    device.credential_rotated_at = datetime.now(UTC)
    await session.flush()
    _after_credential_change(session, device.id)
    # A rotation usually precedes flashing freshly generated firmware —
    # re-publish the retained config so it's waiting on that first connect.
    catalog_service.request_config_publish(session, device.catalog_entry_id)
    return device, secret


# Device credentials as the broker hooks last saw them (QA 2026-11-28, R4).
# EMQX asks the API on every connect and publish; with the database briefly
# unreachable, every device used to be refused and disconnected, which
# stopped all automation. The API runs as one process, so forgetting an entry
# on rotate/disable/delete (forget_device_auth) is enough to keep this exact.
AUTH_CACHE_TTL_S = 600.0
_auth_cache: dict[uuid.UUID, tuple[float, DeviceAuthRecord]] = {}


def forget_device_auth(device_id: uuid.UUID) -> None:
    _auth_cache.pop(device_id, None)


async def cached_device_auth(
    factory: async_sessionmaker[AsyncSession], device_id: uuid.UUID
) -> DeviceAuthRecord | None:
    """lookup_device_for_auth, remembered for AUTH_CACHE_TTL_S. While the
    database can't be reached, a remembered record (even an old one) answers;
    a device never seen by this process is refused, as before. Uses its own
    short session so a database error never reaches the caller's."""
    now = time.monotonic()
    hit = _auth_cache.get(device_id)
    if hit is not None and now - hit[0] < AUTH_CACHE_TTL_S:
        return hit[1]
    try:
        async with factory() as session, session.begin():
            record = await lookup_device_for_auth(session, device_id)
    except (SQLAlchemyError, OSError, TimeoutError):
        if hit is not None:
            log.warning(
                "database unreachable; using the remembered credential of device %s", device_id
            )
            return hit[1]
        raise
    if record is None:
        _auth_cache.pop(device_id, None)
    else:
        _auth_cache[device_id] = (now, record)
    return record


def _after_credential_change(session: AsyncSession, device_id: uuid.UUID) -> None:
    """Forget the remembered credential now, and end live sessions once the
    change is committed."""
    forget_device_auth(device_id)

    async def _disconnect() -> None:
        forget_device_auth(device_id)
        await broker.disconnect_device(str(device_id))

    add_post_commit_callback(session, _disconnect)


async def lookup_device_for_auth(
    session: AsyncSession, device_id: uuid.UUID
) -> DeviceAuthRecord | None:
    result = await session.execute(
        text(
            "SELECT tenant_id, tenant_slug, device_slug, token_hash, status "
            "FROM lookup_device_for_auth(:device_id)"
        ),
        {"device_id": str(device_id)},
    )
    row = result.mappings().first()
    return DeviceAuthRecord(**row) if row is not None else None


async def lookup_device_by_slug(
    session: AsyncSession, tenant_slug: str, device_slug: str
) -> DeviceDirectoryRecord | None:
    result = await session.execute(
        text(
            "SELECT tenant_id, device_id, status "
            "FROM lookup_device_by_slug(:tenant_slug, :device_slug)"
        ),
        {"tenant_slug": tenant_slug, "device_slug": device_slug},
    )
    row = result.mappings().first()
    return DeviceDirectoryRecord(**row) if row is not None else None


async def touch_last_seen(
    session: AsyncSession, device_ids: Sequence[uuid.UUID], seen_at: datetime
) -> None:
    """Batched connection-state update — called once per storage-path flush
    (app.worker's stream_writer_loop), never per-message, so it stays off the
    hot path. Backed by the touch_devices_last_seen SECURITY DEFINER function:
    the worker's session has no tenant context (a flush spans many tenants),
    so a plain UPDATE against RLS-protected `devices` would touch zero rows.
    """
    if not device_ids:
        return
    await session.execute(
        text("SELECT touch_devices_last_seen(:ids, :seen_at)"),
        {"ids": [str(d) for d in device_ids], "seen_at": seen_at},
    )


class StatusDiagnostics(NamedTuple):
    """The status message's diagnostics (generic firmware 0.14.0+)."""

    reset_reason: str | None
    boot_count: int | None
    heap_free: int | None
    heap_min: int | None
    wifi_reconnects: int | None
    faults: list[str] | None
    # An over-the-air update's progress (firmware 1.0.0+), or None.
    ota_state: dict[str, str] | None = None
    # The update keys the firmware trusts (1.0.1+), or None.
    ota_keys: list[str] | None = None


class AlertSettings(NamedTuple):
    muted: bool
    notify_back_online: bool


async def alert_settings(
    factory: async_sessionmaker[AsyncSession], tenant_id: uuid.UUID, device_id: uuid.UUID
) -> AlertSettings:
    """A device's alert settings, for the worker's status path (not the
    readings hot path). The tenant comes from the SECURITY DEFINER topic
    lookup, the same trust boundary record_status_snapshot uses."""
    async with factory() as session, session.begin():
        await set_tenant_context(session, tenant_id)
        row = (
            await session.execute(
                select(Device.alerts_muted_until, Device.notify_back_online).where(
                    Device.id == device_id
                )
            )
        ).one_or_none()
    if row is None:
        return AlertSettings(muted=False, notify_back_online=False)
    muted_until, back = row
    return AlertSettings(
        muted=muted_until is not None and muted_until > datetime.now(UTC),
        notify_back_online=bool(back),
    )


class StatusChange(NamedTuple):
    """What a status snapshot changed, for the worker's device-health alerts:
    a new boot since the last report, sensors that newly stopped answering, and
    an over-the-air update that newly failed or was rolled back."""

    restarted: bool
    new_faults: list[str]
    ota_problem: dict[str, str] | None = None


async def record_status_snapshot(
    factory: async_sessionmaker[AsyncSession],
    tenant_id: uuid.UUID,
    device_id: uuid.UUID,
    *,
    online: bool,
    rssi: int | None,
    battery_pct: int | None,
    uptime_s: int | None,
    fw_version: str | None,
    received_at: datetime,
    diagnostics: StatusDiagnostics | None = None,
) -> StatusChange:
    """Tier A device-health write — called once per retained
    {tenant}/{device}/status message (app.worker._handle_status), a single
    row, not batched like touch_last_seen above: a status message already
    carries a resolved tenant_id (the same device-directory cache the
    telemetry/ack paths use), so this can set_tenant_context and do a plain
    RLS-scoped UPDATE, the same pattern app.commands.service.record_ack uses
    for a worker-side single-row write — no SECURITY DEFINER function needed.
    `received_at` is the worker's own receive time, never the payload's own
    embedded timestamp (CLAUDE.md §4: an LWT's `online: false` fires at an
    unpredictable moment its payload can't reflect).

    Diagnostics are written only from an online report: a Last-Will
    (`online: false`) carries none, and the last known ones are what explain
    why the device went quiet.
    """
    async with factory() as session, session.begin():
        await set_tenant_context(session, tenant_id)
        values: dict[str, Any] = {
            "last_status_at": received_at,
            "last_status_online": online,
            "rssi": rssi,
            "battery_pct": battery_pct,
            "uptime_s": uptime_s,
            "fw_version": fw_version,
        }
        change = StatusChange(restarted=False, new_faults=[])
        if online and diagnostics is not None:
            before = (
                await session.execute(
                    select(Device.boot_count, Device.faults, Device.ota_state).where(
                        Device.id == device_id, Device.tenant_id == tenant_id
                    )
                )
            ).one_or_none()
            old_boots, old_faults, old_ota = (
                (before[0], before[1], before[2]) if before is not None else (None, None, None)
            )
            new_boot = diagnostics.boot_count
            known = set(old_faults or [])
            ota = diagnostics.ota_state
            ota_problem = (
                ota
                if ota is not None
                and ota.get("state") in ("failed", "rolled_back")
                and ota != old_ota
                else None
            )
            change = StatusChange(
                restarted=old_boots is not None and new_boot is not None and new_boot > old_boots,
                new_faults=[f for f in diagnostics.faults or [] if f not in known],
                ota_problem=ota_problem,
            )
            values.update(diagnostics._asdict())
        await session.execute(
            update(Device)
            .where(Device.id == device_id, Device.tenant_id == tenant_id)
            .values(**values)
        )
    return change


async def record_ota_request(
    session: AsyncSession, tenant_id: uuid.UUID, device_id: uuid.UUID, version: str
) -> None:
    """An over-the-air update was requested (app.firmware): remembered so the
    device page can say "Updating to …" until the device runs it."""
    await session.execute(
        update(Device)
        .where(Device.id == device_id, Device.tenant_id == tenant_id)
        .values(ota_target=version, ota_requested_at=datetime.now(UTC), ota_state=None)
    )
    await session.flush()
