"""R1 (QA 2026-11-28): what a device sends is checked before anything acts on
it. Non-finite readings are refused at ingestion and unknown in the
evaluator; timestamps in fractional seconds or milliseconds are understood;
a command value must suit its actuator."""

import math
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from app.catalog.service import actuator_value_problem
from app.ingestion.schemas import IngestRequest, TelemetryPayload
from app.ingestion.service import reading_time
from app.rules.evaluators import MetricValue, RuleState, SignalKey, ThresholdEvaluator
from app.rules.models import Rule


@pytest.mark.parametrize(
    "raw", [b'{"value": NaN}', b'{"value": Infinity}', b'{"value": -Infinity}']
)
def test_non_finite_telemetry_is_refused(raw: bytes) -> None:
    with pytest.raises(ValidationError):
        TelemetryPayload.model_validate_json(raw)


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_non_finite_http_ingest_is_refused(value: float) -> None:
    with pytest.raises(ValidationError):
        IngestRequest(metric="temperature", value=value)


def test_fractional_timestamp_is_kept() -> None:
    ts = datetime.now(UTC).timestamp() - 3600.25
    payload = TelemetryPayload.model_validate_json(f'{{"value": 1, "timestamp": {ts}}}')
    assert reading_time(payload) == datetime.fromtimestamp(ts, tz=UTC)


def test_millisecond_timestamp_is_read_as_milliseconds() -> None:
    ms = int((datetime.now(UTC) - timedelta(minutes=5)).timestamp() * 1000)
    payload = TelemetryPayload.model_validate_json(f'{{"value": 1, "timestamp": {ms}}}')
    assert abs(reading_time(payload).timestamp() - ms / 1000) < 0.001


def test_a_reading_dated_minutes_ahead_gets_server_time() -> None:
    ahead = datetime.now(UTC).timestamp() + 600
    before = datetime.now(UTC)
    stamped = reading_time(TelemetryPayload(value=1.0, timestamp=ahead))
    assert before <= stamped <= datetime.now(UTC)


def test_a_few_seconds_ahead_is_still_the_device_time() -> None:
    ahead = datetime.now(UTC).timestamp() + 20
    assert reading_time(TelemetryPayload(value=1.0, timestamp=ahead)).timestamp() == pytest.approx(
        ahead
    )


def test_integer_and_string_timestamps_still_work() -> None:
    assert (
        TelemetryPayload.model_validate_json(b'{"value": 1, "timestamp": 1770001111}').timestamp
        == 1770001111
    )
    assert (
        TelemetryPayload.model_validate_json(b'{"value": 1, "timestamp": "1770001111"}').timestamp
        == 1770001111
    )


# ---- evaluator: a non-finite value is unknown (second guard) -------------

_DEVICE = "6a7f1c2e-0000-4000-8000-000000000001"
_BASE = datetime(2026, 1, 1, tzinfo=UTC)


def _rule() -> Rule:
    leaf = {
        "kind": "leaf",
        "device_id": _DEVICE,
        "metric": "temperature",
        "operator": ">",
        "rhs": {"source": "static", "value": 30},
        "hysteresis": 2.0,
    }
    return Rule(
        id=__import__("uuid").uuid4(),
        tenant_id=__import__("uuid").uuid4(),
        name="t",
        type="threshold",
        trigger={"type": "metric"},
        condition=leaf,
        execution_policy={
            "strategy": "edge",
            "for_duration": 0,
            "cooldown": 0,
            "clear_for_duration": 0,
        },
        actions=[{"type": "actuator_command", "actuator": "fan", "value": True}],
        clear_actions=[{"type": "actuator_command", "actuator": "fan", "value": False}],
        enabled=True,
    )


@pytest.mark.parametrize("bad", [-math.inf, math.inf, math.nan])
def test_non_finite_value_neither_fires_nor_clears(bad: float) -> None:
    ev, rule, state = ThresholdEvaluator(), _rule(), RuleState()
    snap = lambda v, s: (
        {
            SignalKey(_DEVICE, "temperature"): MetricValue(
                value=v, timestamp=_BASE + timedelta(seconds=s)
            )
        },
        _BASE + timedelta(seconds=s),
    )
    fired = ev.evaluate(rule, *snap(35.0, 0), state)
    assert fired is not None and fired.edge == "fire"
    assert ev.evaluate(rule, *snap(bad, 1), state) is None  # no clear on -inf, no refire on +inf
    assert state.active is True
    cleared = ev.evaluate(rule, *snap(25.0, 2), state)
    assert cleared is not None and cleared.edge == "clear"  # a real reading still clears


def test_non_finite_value_cannot_fire_an_armed_rule() -> None:
    ev, rule, state = ThresholdEvaluator(), _rule(), RuleState()
    snap = (
        {SignalKey(_DEVICE, "temperature"): MetricValue(value=math.inf, timestamp=_BASE)},
        _BASE,
    )
    assert ev.evaluate(rule, *snap, state) is None


# ---- actuator values ------------------------------------------------------

_BOOL = {"key": "fan", "name": "Fan", "value_type": "bool"}
_NUM = {"key": "valve", "name": "Valve", "value_type": "float"}
_ENUM = {
    "key": "mode",
    "name": "Mode",
    "value_type": "string",
    "allowed_values": ["auto", "manual", "off"],
}


@pytest.mark.parametrize(
    "actuator,value,ok",
    [
        (_BOOL, True, True),
        (_BOOL, False, True),
        (_BOOL, "yes", False),
        (_BOOL, 1, False),
        (_NUM, 55.5, True),
        (_NUM, 0, True),
        (_NUM, "abc", False),
        (_NUM, True, False),
        (_NUM, math.inf, False),
        (_ENUM, "auto", True),
        (_ENUM, "bogus", False),
        (_ENUM, 3, False),
    ],
)
def test_actuator_value_problem(actuator: dict[str, object], value: object, ok: bool) -> None:
    assert (actuator_value_problem(actuator, value) is None) is ok
