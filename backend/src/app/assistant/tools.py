"""The assistant's tools (docs/plans/alexa-voice-ai.md, PR 4).

Every tool reads or acts through another module's service, inside the
caller's request session, so RLS scopes it to their workspace. Nothing here
writes on its own: an actuator command is only *proposed* — it waits in
Redis for the person to confirm (service.confirm_action), and then goes
through the shared voice path like Alexa's (TTL, pacing, ack).
"""

import json
import math
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlencode

from sqlalchemy.ext.asyncio import AsyncSession

from app.notifications import service as notifications_service
from app.redis import redis_client
from app.rules import service as rules_service
from app.telemetry import service as telemetry_service
from app.voice import service as voice

PENDING_TTL_SECONDS = 300
MAX_DEVICES = 200


def _tool(name: str, description: str, properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": name,
        "description": description,
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": properties,
            "required": list(properties),
            "additionalProperties": False,
        },
    }


# A fixed list in a fixed order: the tool definitions are the start of the
# cached prompt prefix, so they must not change between requests.
TOOLS: list[dict[str, Any]] = [
    _tool(
        "list_devices",
        "List the workspace's devices: whether each is online, its actuators (key, name, "
        "type, allowed values) and its sensors with the latest reading. A reading marked "
        "stale is unknown: never present it as the current value.",
        {},
    ),
    _tool(
        "get_metric_summary",
        "Minimum, maximum and average of one sensor metric over the last hours, from hourly "
        "averages. Use the device id and metric key from list_devices.",
        {
            "device_id": {"type": "string", "description": "Device id (uuid)."},
            "metric": {"type": "string", "description": "Metric key, e.g. temperature."},
            "hours": {"type": "integer", "description": "How many hours back, 1 to 168."},
        },
    ),
    _tool(
        "list_recent_alerts",
        "The workspace's most recent alerts and notifications, newest first.",
        {"limit": {"type": "integer", "description": "How many, 1 to 20."}},
    ),
    _tool(
        "list_rules",
        "The workspace's automation rules: name, whether enabled, and description.",
        {},
    ),
    _tool(
        "request_actuator_command",
        "Propose switching or setting one actuator. Nothing is sent yet: the person must "
        "confirm. After calling it, say in one short sentence what will happen and ask them "
        "to confirm. Value: 'on' or 'off' for on/off actuators, a number for number "
        "actuators, or one of the allowed values.",
        {
            "device_id": {"type": "string", "description": "Device id (uuid)."},
            "actuator": {"type": "string", "description": "Actuator key from list_devices."},
            "value": {"type": "string", "description": "on, off, a number or an allowed value."},
        },
    ),
    _tool(
        "suggest_rule",
        "Prepare a new automation rule from one of the platform's recipes and give the person "
        "a link that opens it in the rule editor, where they review and save it (nothing is "
        "saved here). Recipes: too-hot (reading above a limit switches an actuator on, and "
        "off again when it drops), reading-high (reading above a limit sends a notification), "
        "humidity-low (reading below a limit sends a notification), tank-low (reading below "
        "a limit switches an actuator off and latches), door-open (an on/off reading on for "
        "2 minutes sends an email), offline (a device disconnects: notification), schedule "
        "(switch an actuator on every day at 22:00; the time is changed in the editor). Use "
        "empty strings for fields a recipe doesn't use.",
        {
            "recipe": {
                "type": "string",
                "enum": [
                    "too-hot",
                    "reading-high",
                    "humidity-low",
                    "tank-low",
                    "door-open",
                    "offline",
                    "schedule",
                ],
            },
            "device_id": {
                "type": "string",
                "description": "The device whose reading (or connection) the rule watches.",
            },
            "metric": {"type": "string", "description": "Metric key it reads, or empty."},
            "actuator_device_id": {
                "type": "string",
                "description": "Device of the actuator to switch, or empty.",
            },
            "actuator": {"type": "string", "description": "Actuator key to switch, or empty."},
            "threshold": {"type": "string", "description": "The limit as a number, or empty."},
        },
    ),
]


class ToolError(Exception):
    """Told back to the model as an is_error tool result."""


@dataclass(frozen=True)
class PendingAction:
    id: str
    device_id: uuid.UUID
    device_name: str
    actuator: str
    actuator_name: str
    value: Any

    @property
    def summary(self) -> str:
        shown = ("on" if self.value else "off") if isinstance(self.value, bool) else self.value
        return f"{self.device_name} {self.actuator_name} → {shown}"


@dataclass
class ToolContext:
    session: AsyncSession
    tenant_id: uuid.UUID
    user_id: uuid.UUID
    can_control: bool
    pending: PendingAction | None = None
    rule_link: str | None = None


def _uuid(raw: object) -> uuid.UUID:
    try:
        return uuid.UUID(str(raw))
    except ValueError as exc:
        raise ToolError("That isn't a device id from list_devices.") from exc


async def _list_devices(ctx: ToolContext) -> Any:
    devices = await voice.list_devices(ctx.session, ctx.tenant_id)
    return [
        {
            "id": str(d.id),
            "name": d.name,
            "online": d.online,
            "actuators": [
                {
                    "key": a.key,
                    "name": a.name,
                    "type": a.value_type,
                    "allowed_values": a.allowed_values,
                }
                for a in d.actuators
            ],
            "sensors": [
                {
                    "key": s.key,
                    "name": s.name,
                    "unit": s.unit,
                    "value": s.value if s.fresh else None,
                    "stale": not s.fresh,
                }
                for s in d.sensors
            ],
        }
        for d in devices[:MAX_DEVICES]
    ]


async def _metric_summary(ctx: ToolContext, args: dict[str, Any]) -> Any:
    device_id = _uuid(args.get("device_id"))
    hours = max(1, min(168, int(args.get("hours") or 24)))
    to = datetime.now(UTC)
    data = await telemetry_service.get_range(
        ctx.session,
        ctx.tenant_id,
        device_id,
        str(args.get("metric")),
        to - timedelta(hours=hours),
        to,
        "1h",
    )
    values = [p.value for p in data.points if p.value is not None and math.isfinite(p.value)]
    if not values:
        return {"hours": hours, "points": 0, "note": "No readings in that period."}
    return {
        "hours": hours,
        "points": len(values),
        "min": round(min(values), 3),
        "max": round(max(values), 3),
        "avg": round(sum(values) / len(values), 3),
        "last_hour_avg": round(values[-1], 3),
    }


async def _recent_alerts(ctx: ToolContext, args: dict[str, Any]) -> Any:
    limit = max(1, min(20, int(args.get("limit") or 10)))
    items = await notifications_service.list_notifications(ctx.session, ctx.tenant_id, limit=limit)
    return [
        {
            "message": n.message,
            "severity": n.severity,
            "at": n.created_at.isoformat(),
            "acknowledged": n.acknowledged_at is not None,
            "cleared": n.cleared_at is not None,
        }
        for n in items
    ]


async def _list_rules(ctx: ToolContext) -> Any:
    rules = await rules_service.list_all_rules(ctx.session, ctx.tenant_id)
    return [
        {"name": r.name, "enabled": r.enabled, "description": r.description}
        for r in rules[:MAX_DEVICES]
    ]


def _parse_value(actuator: voice.VoiceActuator, raw: str) -> Any:
    text = raw.strip()
    if actuator.value_type == "bool":
        lowered = text.lower()
        if lowered in ("on", "true", "1", "encendido", "encender"):
            return True
        if lowered in ("off", "false", "0", "apagado", "apagar"):
            return False
        raise ToolError("Use on or off for this actuator.")
    if actuator.allowed_values:
        for allowed in actuator.allowed_values:
            if str(allowed).lower() == text.lower():
                return allowed
        raise ToolError(f"Allowed values: {', '.join(str(v) for v in actuator.allowed_values)}.")
    if actuator.value_type == "float":
        try:
            number = float(text)
        except ValueError as exc:
            raise ToolError("This actuator takes a number.") from exc
        if not math.isfinite(number):
            raise ToolError("This actuator takes a number.")
        return number
    return text


def _pending_key(action_id: str) -> str:
    return f"assistant:pending:{action_id}"


async def _request_command(ctx: ToolContext, args: dict[str, Any]) -> Any:
    if not ctx.can_control:
        raise ToolError("This person's role can't control devices; only owners and admins can.")
    device = await voice.get_device(ctx.session, ctx.tenant_id, _uuid(args.get("device_id")))
    if device is None:
        raise ToolError("No such device in this workspace.")
    actuator = device.actuator(str(args.get("actuator")))
    if actuator is None:
        raise ToolError("That device has no actuator with this key.")
    value = _parse_value(actuator, str(args.get("value", "")))
    action = PendingAction(
        id=secrets.token_urlsafe(16),
        device_id=device.id,
        device_name=device.name,
        actuator=actuator.key,
        actuator_name=actuator.name,
        value=value,
    )
    await redis_client.set(
        _pending_key(action.id),
        json.dumps(
            {
                "tenant_id": str(ctx.tenant_id),
                "user_id": str(ctx.user_id),
                "device_id": str(action.device_id),
                "device_name": action.device_name,
                "actuator": action.actuator,
                "actuator_name": action.actuator_name,
                "value": action.value,
            }
        ),
        ex=PENDING_TTL_SECONDS,
    )
    ctx.pending = action
    return {
        "status": "waiting_for_confirmation",
        "summary": action.summary,
        "device_online": device.online,
    }


_READING_RECIPES = {"too-hot", "reading-high", "humidity-low", "tank-low", "door-open"}
_SWITCH_RECIPES = {"too-hot", "tank-low", "schedule"}


async def _suggest_rule(ctx: ToolContext, args: dict[str, Any]) -> Any:
    if not ctx.can_control:
        raise ToolError("Only owners and admins can create rules.")
    recipe = str(args.get("recipe"))
    params: dict[str, str] = {"recipe": recipe}
    if recipe != "schedule":
        device = await voice.get_device(ctx.session, ctx.tenant_id, _uuid(args.get("device_id")))
        if device is None:
            raise ToolError("No such device in this workspace.")
        params["device"] = str(device.id)
        if recipe in _READING_RECIPES:
            metric = str(args.get("metric") or "")
            if not any(sensor.key == metric for sensor in device.sensors):
                raise ToolError("That device has no sensor with this metric key.")
            params["metric"] = metric
    if recipe in _SWITCH_RECIPES:
        target = await voice.get_device(
            ctx.session, ctx.tenant_id, _uuid(args.get("actuator_device_id"))
        )
        actuator = target.actuator(str(args.get("actuator") or "")) if target else None
        if target is None or actuator is None or actuator.value_type != "bool":
            raise ToolError("This recipe needs an on/off actuator from list_devices.")
        params["actuatorDevice"] = str(target.id)
        params["actuator"] = actuator.key
    threshold = str(args.get("threshold") or "").strip()
    if threshold and recipe in _READING_RECIPES:
        try:
            number = float(threshold)
        except ValueError as exc:
            raise ToolError("The threshold must be a number.") from exc
        if not math.isfinite(number):
            raise ToolError("The threshold must be a number.")
        params["value"] = f"{number:g}"
    ctx.rule_link = f"/rules/new?{urlencode(params)}"
    return {
        "status": "ready_to_review",
        "note": "A button opens it in the rule editor; the person reviews and saves it there.",
    }


async def take_pending(
    action_id: str, tenant_id: uuid.UUID, user_id: uuid.UUID
) -> PendingAction | None:
    """The proposed command, once: only for the person it was proposed to."""
    raw = await redis_client.getdel(_pending_key(action_id))
    if raw is None:
        return None
    data = json.loads(raw)
    if data["tenant_id"] != str(tenant_id) or data["user_id"] != str(user_id):
        return None
    return PendingAction(
        id=action_id,
        device_id=uuid.UUID(data["device_id"]),
        device_name=data["device_name"],
        actuator=data["actuator"],
        actuator_name=data["actuator_name"],
        value=data["value"],
    )


async def run(ctx: ToolContext, name: str, args: dict[str, Any]) -> Any:
    if name == "list_devices":
        return await _list_devices(ctx)
    if name == "get_metric_summary":
        return await _metric_summary(ctx, args)
    if name == "list_recent_alerts":
        return await _recent_alerts(ctx, args)
    if name == "list_rules":
        return await _list_rules(ctx)
    if name == "request_actuator_command":
        return await _request_command(ctx, args)
    if name == "suggest_rule":
        return await _suggest_rule(ctx, args)
    raise ToolError(f"Unknown tool {name}.")
