"""Alexa Smart Home (payload v3): Discovery, ReportState and control
directives, answered from the shared voice service (docs/plans/alexa-voice-ai.md
PR 2). The Lambda `iodriven-alexa` forwards each directive here with the
person's account-linking token; everything below already runs as that person
in that workspace (RLS).

Endpoints:
- one per actuator, `{device_id}:{key}`, named "<device> <actuator>":
  on/off → PowerController, a fixed list of values → ModeController,
  a number → RangeController (0–100; the catalog has no generic range).
- one per device with sensors, `{device_id}`, named "<device>": a temperature
  in °C/°F → TemperatureSensor, other numbers → read-only RangeController,
  on/off readings → read-only ToggleController.

Labels we generate are sent for every supported locale (en-US, es-US, es-MX);
device, actuator and metric names are the workspace's own text, sent as is.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.voice import service as voice
from app.voice.service import VoiceActuator, VoiceDevice, VoiceSensor

LOCALES = ("en-US", "es-US", "es-MX")
MANUFACTURER = "IO Driven"
SOURCE = "alexa"
RANGE_MIN, RANGE_MAX = 0.0, 100.0

Json = dict[str, Any]


class DirectiveError(Exception):
    """An Alexa ErrorResponse type (ENDPOINT_UNREACHABLE, NO_SUCH_ENDPOINT, …)."""

    def __init__(self, error_type: str, message: str, extra: Json | None = None) -> None:
        super().__init__(message)
        self.error_type = error_type
        self.message = message
        self.extra = extra or {}


# ---- discovery -----------------------------------------------------------


def _text(value: str) -> list[Json]:
    return [{"@type": "text", "value": {"text": value[:128], "locale": loc}} for loc in LOCALES]


def _interface(name: str, version: str = "3", **extra: Any) -> Json:
    return {"type": "AlexaInterface", "interface": name, "version": version, **extra}


def _props(name: str, *, controllable: bool = True, proactive: bool = False) -> Json:
    props: Json = {
        "supported": [{"name": name}],
        "proactivelyReported": proactive,
        "retrievable": True,
    }
    if not controllable:
        props["nonControllable"] = True
    return props


def _base_capabilities() -> list[Json]:
    return [
        _interface("Alexa"),
        _interface("Alexa.EndpointHealth", properties=_props("connectivity")),
    ]


def _unit_of_measure(unit: str | None) -> str | None:
    u = (unit or "").strip().lower()
    if u in ("°c", "c", "ºc"):
        return "Alexa.Unit.Temperature.Celsius"
    if u in ("°f", "f", "ºf"):
        return "Alexa.Unit.Temperature.Fahrenheit"
    if u == "%":
        return "Alexa.Unit.Percent"
    return None


def _temperature_scale(sensor: VoiceSensor) -> str | None:
    unit = _unit_of_measure(sensor.unit)
    if unit == "Alexa.Unit.Temperature.Celsius":
        return "CELSIUS"
    if unit == "Alexa.Unit.Temperature.Fahrenheit":
        return "FAHRENHEIT"
    return None


def _mode_value(key: str, value: Any) -> str:
    return f"{key}.{value}"


def _is_mode(actuator: VoiceActuator) -> bool:
    return bool(actuator.allowed_values) and actuator.value_type != "bool"


def _actuator_endpoint(device: VoiceDevice, actuator: VoiceActuator) -> Json | None:
    caps = _base_capabilities()
    if actuator.value_type == "bool":
        caps.append(
            _interface(
                "Alexa.PowerController",
                properties=_props("powerState", proactive=settings.alexa_events_enabled),
            )
        )
        category = "SWITCH"
    elif _is_mode(actuator):
        caps.append(
            _interface(
                "Alexa.ModeController",
                instance=actuator.key,
                capabilityResources={"friendlyNames": _text(actuator.name)},
                properties=_props("mode", proactive=settings.alexa_events_enabled),
                configuration={
                    "ordered": False,
                    "supportedModes": [
                        {
                            "value": _mode_value(actuator.key, v),
                            "modeResources": {"friendlyNames": _text(str(v))},
                        }
                        for v in actuator.allowed_values or []
                    ],
                },
            )
        )
        category = "OTHER"
    elif actuator.value_type == "float":
        caps.append(
            _interface(
                "Alexa.RangeController",
                instance=actuator.key,
                capabilityResources={"friendlyNames": _text(actuator.name)},
                properties=_props("rangeValue", proactive=settings.alexa_events_enabled),
                configuration={
                    "supportedRange": {
                        "minimumValue": RANGE_MIN,
                        "maximumValue": RANGE_MAX,
                        "precision": 1,
                    }
                },
            )
        )
        category = "OTHER"
    else:
        return None  # free text can't be spoken
    return {
        "endpointId": f"{device.id}:{actuator.key}",
        "manufacturerName": MANUFACTURER,
        "description": f"{actuator.name} · {device.name}"[:128],
        "friendlyName": f"{device.name} {actuator.name}"[:128],
        "displayCategories": [category],
        "capabilities": caps,
    }


def _temperature_sensor(device: VoiceDevice) -> VoiceSensor | None:
    """The one reading Alexa's TemperatureSensor gets (one per endpoint):
    a °C/°F metric, preferring one whose key says temperature."""
    candidates = [s for s in device.sensors if s.data_type != "bool" and _temperature_scale(s)]
    candidates.sort(key=lambda s: "temp" not in s.key.lower())
    return candidates[0] if candidates else None


def _sensor_endpoint(device: VoiceDevice) -> Json | None:
    if not device.sensors:
        return None
    caps = _base_capabilities()
    temperature = _temperature_sensor(device)
    if temperature is not None:
        caps.append(_interface("Alexa.TemperatureSensor", properties=_props("temperature")))
    for s in device.sensors:
        if s is temperature:
            continue
        if s.data_type == "bool":
            caps.append(
                _interface(
                    "Alexa.ToggleController",
                    instance=s.key,
                    capabilityResources={"friendlyNames": _text(s.name)},
                    properties=_props("toggleState", controllable=False),
                )
            )
            continue
        config: Json = {
            "supportedRange": {"minimumValue": -100000, "maximumValue": 100000, "precision": 0.1}
        }
        unit = _unit_of_measure(s.unit)
        if unit:
            config["unitOfMeasure"] = unit
        caps.append(
            _interface(
                "Alexa.RangeController",
                instance=s.key,
                capabilityResources={"friendlyNames": _text(s.name)},
                properties=_props("rangeValue", controllable=False),
                configuration=config,
            )
        )
    return {
        "endpointId": str(device.id),
        "manufacturerName": MANUFACTURER,
        "description": f"{device.name} · sensors"[:128],
        "friendlyName": device.name[:128],
        "displayCategories": ["TEMPERATURE_SENSOR" if temperature else "OTHER"],
        "capabilities": caps,
    }


def discovery_endpoints(devices: list[VoiceDevice]) -> list[Json]:
    endpoints = []
    for device in devices:
        for actuator in device.actuators:
            endpoint = _actuator_endpoint(device, actuator)
            if endpoint is not None:
                endpoints.append(endpoint)
        sensor = _sensor_endpoint(device)
        if sensor is not None:
            endpoints.append(sensor)
    return endpoints[:300]  # Alexa's per-account endpoint limit


# ---- state ---------------------------------------------------------------


def _iso(when: datetime | None = None) -> str:
    return (when or datetime.now(UTC)).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.00Z")


def _prop(
    namespace: str, name: str, value: Any, when: datetime | None = None, **extra: Any
) -> Json:
    age_ms = 0
    if when is not None:
        age_ms = max(0, int((datetime.now(UTC) - when).total_seconds() * 1000))
    return {
        "namespace": namespace,
        "name": name,
        "value": value,
        "timeOfSample": _iso(when),
        "uncertaintyInMilliseconds": age_ms,
        **extra,
    }


def connectivity_property(online: bool) -> Json:
    return _prop(
        "Alexa.EndpointHealth", "connectivity", {"value": "OK" if online else "UNREACHABLE"}
    )


def _connectivity(device: VoiceDevice) -> Json:
    return connectivity_property(device.online)


def actuator_property(actuator: VoiceActuator, value: Any) -> Json | None:
    if actuator.value_type == "bool":
        if not isinstance(value, bool):
            return None
        return _prop("Alexa.PowerController", "powerState", "ON" if value else "OFF")
    if _is_mode(actuator):
        return _prop(
            "Alexa.ModeController", "mode", _mode_value(actuator.key, value), instance=actuator.key
        )
    if actuator.value_type == "float" and isinstance(value, int | float):
        return _prop("Alexa.RangeController", "rangeValue", value, instance=actuator.key)
    return None


def sensor_properties(device: VoiceDevice) -> list[Json]:
    """Fresh readings only: stale data is unknown, never reported as a value."""
    props = []
    temperature = _temperature_sensor(device)
    for s in device.sensors:
        if not s.fresh or s.value is None:
            continue
        if s is temperature:
            scale = _temperature_scale(s)
            props.append(
                _prop(
                    "Alexa.TemperatureSensor",
                    "temperature",
                    {"value": s.value, "scale": scale},
                    s.seen_at,
                )
            )
        elif s.data_type == "bool":
            props.append(
                _prop(
                    "Alexa.ToggleController",
                    "toggleState",
                    "ON" if s.value else "OFF",
                    s.seen_at,
                    instance=s.key,
                )
            )
        else:
            props.append(
                _prop("Alexa.RangeController", "rangeValue", s.value, s.seen_at, instance=s.key)
            )
    return props


# ---- directives ----------------------------------------------------------


def _header(namespace: str, name: str, correlation: str | None = None) -> Json:
    header: Json = {
        "namespace": namespace,
        "name": name,
        "payloadVersion": "3",
        "messageId": str(uuid.uuid4()),
    }
    if correlation:
        header["correlationToken"] = correlation
    return header


def _endpoint_echo(directive: Json) -> Json:
    endpoint = directive.get("endpoint") or {}
    echo: Json = {"endpointId": endpoint.get("endpointId", "")}
    if isinstance(endpoint.get("scope"), dict):
        echo["scope"] = endpoint["scope"]
    return echo


def response(directive: Json, properties: list[Json], name: str = "Response") -> Json:
    correlation = (directive.get("header") or {}).get("correlationToken")
    return {
        "event": {
            "header": _header("Alexa", name, correlation),
            "endpoint": _endpoint_echo(directive),
            "payload": {},
        },
        "context": {"properties": properties},
    }


def error_response(directive: Json, err: DirectiveError) -> Json:
    correlation = (directive.get("header") or {}).get("correlationToken")
    event: Json = {
        "header": _header("Alexa", "ErrorResponse", correlation),
        "payload": {"type": err.error_type, "message": err.message, **err.extra},
    }
    if directive.get("endpoint"):
        event["endpoint"] = _endpoint_echo(directive)
    return {"event": event}


def _parse_endpoint_id(endpoint_id: str) -> tuple[uuid.UUID, str | None]:
    device_part, _, key = endpoint_id.partition(":")
    try:
        return uuid.UUID(device_part), key or None
    except ValueError as exc:
        raise DirectiveError("NO_SUCH_ENDPOINT", "Unknown endpoint.") from exc


async def _target(
    session: AsyncSession, tenant_id: uuid.UUID, directive: Json
) -> tuple[VoiceDevice, VoiceActuator | None]:
    endpoint_id = str((directive.get("endpoint") or {}).get("endpointId", ""))
    device_id, key = _parse_endpoint_id(endpoint_id)
    device = await voice.get_device(session, tenant_id, device_id)
    if device is None:
        raise DirectiveError("NO_SUCH_ENDPOINT", "This device no longer exists.")
    if key is None:
        return device, None
    actuator = device.actuator(key)
    if actuator is None:
        raise DirectiveError("NO_SUCH_ENDPOINT", "This device no longer has that actuator.")
    return device, actuator


async def report_state(session: AsyncSession, tenant_id: uuid.UUID, directive: Json) -> Json:
    device, actuator = await _target(session, tenant_id, directive)
    if not device.online:
        raise DirectiveError("ENDPOINT_UNREACHABLE", "The device is offline.")
    properties = [_connectivity(device)]
    if actuator is not None:
        known, value = await voice.actuator_state(session, tenant_id, device.id, actuator.key)
        prop = actuator_property(actuator, value) if known else None
        if prop is not None:
            properties.append(prop)
    else:
        properties.extend(sensor_properties(device))
    return response(directive, properties, name="StateReport")


def _requested_value(
    actuator: VoiceActuator, namespace: str, name: str, payload: Json, current: Any
) -> Any:
    if namespace == "Alexa.PowerController" and actuator.value_type == "bool":
        return name == "TurnOn"
    if namespace == "Alexa.ModeController" and name == "SetMode" and _is_mode(actuator):
        mode = str(payload.get("mode", ""))
        for v in actuator.allowed_values or []:
            if _mode_value(actuator.key, v) == mode:
                return v
        raise DirectiveError("INVALID_VALUE", "That isn't one of its settings.")
    if (
        namespace == "Alexa.RangeController"
        and actuator.value_type == "float"
        and not _is_mode(actuator)
    ):
        if name == "SetRangeValue":
            target = payload.get("rangeValue")
        elif name == "AdjustRangeValue":
            delta = payload.get("rangeValueDelta")
            base = current if isinstance(current, int | float) else 0
            target = base + delta if isinstance(delta, int | float) else None
        else:
            target = None
        if isinstance(target, bool) or not isinstance(target, int | float):
            raise DirectiveError("INVALID_VALUE", "That isn't a number.")
        if not RANGE_MIN <= target <= RANGE_MAX:
            raise DirectiveError(
                "VALUE_OUT_OF_RANGE",
                "That's outside what it can be set to.",
                {"validRange": {"minimumValue": RANGE_MIN, "maximumValue": RANGE_MAX}},
            )
        return float(target)
    raise DirectiveError("INVALID_DIRECTIVE", "That endpoint doesn't take this command.")


async def control(
    session: AsyncSession, tenant_id: uuid.UUID, user_id: uuid.UUID, directive: Json
) -> Json:
    header = directive.get("header") or {}
    namespace, name = str(header.get("namespace")), str(header.get("name"))
    device, actuator = await _target(session, tenant_id, directive)
    if actuator is None:
        raise DirectiveError("INVALID_DIRECTIVE", "Sensors can't be switched.")
    if header.get("instance") not in (None, actuator.key):
        raise DirectiveError("INVALID_DIRECTIVE", "Unknown setting.")
    if not device.online:
        raise DirectiveError("ENDPOINT_UNREACHABLE", "The device is offline.")
    _, current = await voice.actuator_state(session, tenant_id, device.id, actuator.key)
    value = _requested_value(actuator, namespace, name, directive.get("payload") or {}, current)
    result = await voice.command_and_wait(
        session,
        tenant_id,
        user_id,
        device.id,
        actuator.key,
        value,
        source=SOURCE,
        timeout=settings.alexa_ack_timeout_seconds,
    )
    if result.outcome in ("offline", "timeout"):
        raise DirectiveError("ENDPOINT_UNREACHABLE", "The device didn't confirm the change.")
    if result.outcome == "not_found":
        raise DirectiveError("NO_SUCH_ENDPOINT", "This actuator no longer exists.")
    if result.outcome == "invalid":
        raise DirectiveError("INVALID_VALUE", result.detail or "Invalid value.")
    properties = [_connectivity(device)]
    prop = actuator_property(actuator, value)
    if prop is not None:
        properties.append(prop)
    return response(directive, properties)


def accept_grant_response() -> Json:
    return {
        "event": {
            "header": _header("Alexa.Authorization", "AcceptGrant.Response"),
            "payload": {},
        }
    }


def accept_grant_error(message: str) -> Json:
    return {
        "event": {
            "header": _header("Alexa.Authorization", "ErrorResponse"),
            "payload": {"type": "ACCEPT_GRANT_FAILED", "message": message},
        }
    }


def discovery_response(endpoints: list[Json]) -> Json:
    return {
        "event": {
            "header": _header("Alexa.Discovery", "Discover.Response"),
            "payload": {"endpoints": endpoints},
        }
    }


async def handle(
    session: AsyncSession, tenant_id: uuid.UUID, user_id: uuid.UUID, directive: Json
) -> Json:
    """One directive → one Alexa event. Never raises for a bad directive:
    Alexa gets an ErrorResponse instead."""
    header = directive.get("header") or {}
    namespace, name = header.get("namespace"), header.get("name")
    try:
        if namespace == "Alexa.Discovery" and name == "Discover":
            devices = await voice.list_devices(session, tenant_id)
            return discovery_response(discovery_endpoints(devices))
        if namespace == "Alexa" and name == "ReportState":
            return await report_state(session, tenant_id, directive)
        if namespace in ("Alexa.PowerController", "Alexa.RangeController", "Alexa.ModeController"):
            return await control(session, tenant_id, user_id, directive)
        raise DirectiveError("INVALID_DIRECTIVE", "Not supported.")
    except DirectiveError as err:
        return error_response(directive, err)
