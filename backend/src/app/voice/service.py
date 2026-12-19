"""What voice platforms and the assistant see and do: one shared path
(docs/plans/alexa-voice-ai.md). Alexa (app.alexa) and later the AI assistant
read devices and state, and send commands, only through here, and commands
go through the commands service like the dashboard's own (TTL, pacing, ack).

API process only: these read the database and wait for acks, so they never
run on the hot path (CLAUDE.md §9.1).
"""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog import service as catalog_service
from app.commands import service as commands_service
from app.devices import service as devices_service
from app.health import service as health_service
from app.tenants import service as tenants_service


@dataclass(frozen=True)
class VoiceActuator:
    key: str
    name: str
    value_type: str  # "bool" | "float" | "string"
    allowed_values: list[Any] | None


@dataclass(frozen=True)
class VoiceSensor:
    key: str
    name: str
    unit: str | None
    data_type: str  # "float" | "bool"
    value: float | None
    seen_at: datetime | None
    max_age_seconds: int

    @property
    def fresh(self) -> bool:
        """Stale or missing data is unknown, never a value (CLAUDE.md §5)."""
        if self.value is None or self.seen_at is None:
            return False
        return datetime.now(UTC) - self.seen_at <= timedelta(seconds=self.max_age_seconds)


@dataclass(frozen=True)
class VoiceDevice:
    id: uuid.UUID
    name: str
    slug: str
    online: bool
    actuators: list[VoiceActuator] = field(default_factory=list)
    sensors: list[VoiceSensor] = field(default_factory=list)

    def actuator(self, key: str) -> VoiceActuator | None:
        return next((a for a in self.actuators if a.key == key), None)


def _actuators(raw: list[dict[str, Any]]) -> list[VoiceActuator]:
    return [
        VoiceActuator(
            key=a["key"],
            name=str(a.get("name") or a["key"]),
            value_type=str(a.get("value_type") or "bool"),
            allowed_values=list(a["allowed_values"]) if a.get("allowed_values") else None,
        )
        for a in raw
        if isinstance(a.get("key"), str) and a["key"]
    ]


def _sensors(raw: list[dict[str, Any]], health: dict[str, Any]) -> list[VoiceSensor]:
    sensors = []
    for m in raw:
        key = m.get("key")
        if not isinstance(key, str) or not key:
            continue
        row = health.get(key)
        sensors.append(
            VoiceSensor(
                key=key,
                name=str(m.get("name") or key),
                unit=m.get("unit"),
                data_type=str(m.get("data_type") or "float"),
                value=row.last_value if row is not None else None,
                seen_at=row.last_seen_at if row is not None else None,
                max_age_seconds=health_service.derive_max_age(
                    str(m.get("publish") or "periodic"), m.get("publish_interval_seconds")
                ),
            )
        )
    return sensors


async def list_devices(session: AsyncSession, tenant_id: uuid.UUID) -> list[VoiceDevice]:
    """Every active device with its actuators and sensors (decision 2026-12-16:
    everything in the workspace is exposed, no opt-in)."""
    devices = [
        d
        for d in await devices_service.list_devices(session, tenant_id)
        if devices_service.is_active(d)
    ]
    entries = {e.id: e for e in await catalog_service.list_catalog_entries(session, tenant_id)}
    health: dict[uuid.UUID, dict[str, Any]] = {}
    for row in await health_service.list_for_tenant(session, tenant_id):
        health.setdefault(row.device_id, {})[row.metric] = row
    result = []
    for d in sorted(devices, key=lambda d: (d.name.lower(), str(d.id))):
        entry = entries.get(d.catalog_entry_id)
        result.append(
            VoiceDevice(
                id=d.id,
                name=d.name,
                slug=d.slug,
                online=devices_service.connection_state(d) == "online",
                actuators=_actuators(list(entry.actuators or [])) if entry else [],
                sensors=_sensors(list(entry.metrics or []), health.get(d.id, {})) if entry else [],
            )
        )
    return result


async def get_device(
    session: AsyncSession, tenant_id: uuid.UUID, device_id: uuid.UUID
) -> VoiceDevice | None:
    for device in await list_devices(session, tenant_id):
        if device.id == device_id:
            return device
    return None


async def actuator_state(
    session: AsyncSession, tenant_id: uuid.UUID, device_id: uuid.UUID, key: str
) -> tuple[bool, Any]:
    """(known, value): the last value the device acknowledged."""
    return await commands_service.last_acked_value(session, tenant_id, device_id, key)


CommandOutcome = Literal["acked", "timeout", "offline", "not_found", "invalid"]


@dataclass(frozen=True)
class CommandResult:
    outcome: CommandOutcome
    detail: str = ""


async def command_and_wait(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    device_id: uuid.UUID,
    key: str,
    value: Any,
    *,
    source: str,
    timeout: float,
) -> CommandResult:
    """Send one actuator command and wait for the device to acknowledge it.

    An offline device gets nothing (decision 2026-12-16: the voice platform
    says it's unreachable rather than "OK" for a change that may land hours
    later). The caller must have checked the person may control devices.
    """
    try:
        device = await devices_service.get_device(session, tenant_id, device_id)
    except devices_service.DeviceNotFoundError:
        return CommandResult("not_found")
    if not devices_service.is_active(device):
        return CommandResult("not_found")
    actuators = await catalog_service.actuator_definitions(
        session, tenant_id, device.catalog_entry_id
    )
    definition = actuators.get(key)
    if definition is None:
        return CommandResult("not_found")
    problem = catalog_service.actuator_value_problem(definition, value)
    if problem:
        return CommandResult("invalid", problem)
    if devices_service.connection_state(device) != "online":
        return CommandResult("offline")
    command_id = await commands_service.request_manual_command(
        session,
        tenant_id,
        device.id,
        device.slug,
        key,
        value,
        requested_by=user_id,
        source=source,
    )
    outcome = await commands_service.wait_for_ack(
        session, tenant_id, device.id, key, command_id, value, timeout
    )
    return CommandResult(outcome)


async def workspace_name(session: AsyncSession, tenant_id: uuid.UUID) -> str:
    return (await tenants_service.get_tenant(session, tenant_id)).name


async def actuator_for(
    session: AsyncSession, tenant_id: uuid.UUID, device_id: uuid.UUID, key: str
) -> VoiceActuator | None:
    """One actuator's definition, without listing the whole workspace."""
    try:
        device = await devices_service.get_device(session, tenant_id, device_id)
    except devices_service.DeviceNotFoundError:
        return None
    actuators = await catalog_service.actuator_definitions(
        session, tenant_id, device.catalog_entry_id
    )
    found = _actuators([a for a in actuators.values() if a.get("key") == key])
    return found[0] if found else None
