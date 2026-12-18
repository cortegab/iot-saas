"""Alexa Smart Home (app.alexa): discovery, state and control directives
through POST /alexa/directive, with a real account-linking token, the real
app, iot_test Postgres and RLS. The device's ack is simulated: when the API
publishes the manual-command request, the test records the acknowledged
command the way the worker would.
"""

import base64
import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.alexa import events as alexa_events
from app.commands import service as commands_service
from app.config import settings

SECRET = "alexa-test-secret"
REDIRECT = "https://pitangui.amazon.com/api/skill/link/MYNWLISIRJUWZ"
Json = dict[str, Any]


@pytest.fixture(autouse=True)
def _alexa_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "alexa_oauth_client_secret", SecretStr(SECRET))
    monkeypatch.setattr(settings, "alexa_ack_timeout_seconds", 0.6)


async def _setup(client: httpx.AsyncClient, admin_session: AsyncSession) -> dict[str, Any]:
    reg = await client.post(
        "/auth/register",
        json={"email": "alexa@example.com", "password": "hunter2hunter2", "tenant_name": "Farm"},
    )
    user = reg.json()
    tenant_id = user["memberships"][0]["tenant_id"]
    headers = {"authorization": f"Bearer {user['access_token']}", "x-tenant-id": tenant_id}
    entry = await client.post(
        "/catalog",
        json={
            "name": "Greenhouse box",
            "metrics": [
                {"name": "Temperature", "key": "temperature", "unit": "°C"},
                {"name": "Humidity", "key": "humidity", "unit": "%"},
                {"name": "Door", "key": "door", "data_type": "bool"},
            ],
            "actuators": [
                {"name": "Fan", "key": "fan"},
                {"name": "Dimmer", "key": "dimmer", "value_type": "float"},
                {
                    "name": "Valve",
                    "key": "valve",
                    "value_type": "string",
                    "allowed_values": ["open", "half", "closed"],
                },
            ],
        },
        headers=headers,
    )
    assert entry.status_code == 201, entry.text
    device = await client.post(
        "/devices",
        json={"name": "Greenhouse 1", "catalog_entry_id": entry.json()["id"]},
        headers=headers,
    )
    assert device.status_code == 201, device.text
    device_id = device.json()["device"]["id"]

    await admin_session.execute(
        text("UPDATE devices SET last_status_online = true WHERE id = :id"), {"id": device_id}
    )
    now = datetime.now(UTC)
    for metric, value, seen in (
        ("temperature", 27.5, now),
        ("humidity", 61.0, now - timedelta(days=2)),  # stale
        ("door", 1.0, now),
    ):
        await admin_session.execute(
            text(
                "INSERT INTO device_metric_health "
                "(id, tenant_id, device_id, metric, last_value, last_seen_at, updated_at) "
                "VALUES (:id, :t, :d, :m, :v, :s, now())"
            ),
            {
                "id": uuid.uuid4(),
                "t": tenant_id,
                "d": device_id,
                "m": metric,
                "v": value,
                "s": seen,
            },
        )
    await admin_session.commit()

    code_resp = await client.post(
        "/oauth/authorize/request",
        json={
            "client_id": "alexa",
            "redirect_uri": REDIRECT,
            "response_type": "code",
            "scope": "devices:control assistant:use",
            "state": "s",
            "decision": "allow",
            "tenant_id": tenant_id,
        },
        headers={"authorization": f"Bearer {user['access_token']}"},
    )
    code = parse_qs(urlparse(code_resp.json()["redirect_url"]).query)["code"][0]
    basic = base64.b64encode(f"alexa:{SECRET}".encode()).decode()
    tokens = await client.post(
        "/oauth/token",
        data={"grant_type": "authorization_code", "code": code, "redirect_uri": REDIRECT},
        headers={"authorization": f"Basic {basic}"},
    )
    return {
        "token": tokens.json()["access_token"],
        "device_id": device_id,
        "tenant_id": tenant_id,
        "headers": headers,
    }


def _directive(namespace: str, name: str, endpoint_id: str | None = None, **payload: Any) -> Json:
    directive: Json = {
        "header": {
            "namespace": namespace,
            "name": name,
            "payloadVersion": "3",
            "messageId": str(uuid.uuid4()),
            "correlationToken": "corr-1",
        },
        "payload": payload,
    }
    if endpoint_id:
        directive["endpoint"] = {
            "endpointId": endpoint_id,
            "scope": {"type": "BearerToken", "token": "x"},
        }
    return {"directive": directive}


async def _send(client: httpx.AsyncClient, token: str, body: Json) -> Json:
    resp = await client.post(
        "/alexa/directive", json=body, headers={"authorization": f"Bearer {token}"}
    )
    assert resp.status_code == 200, resp.text
    result: Json = resp.json()
    return result


def _acking(admin_session: AsyncSession, published: list[Json]) -> Any:
    async def _publish(channel: str, payload: str) -> int:
        if channel != commands_service.MANUAL_COMMAND_CHANNEL:
            return 0
        data = json.loads(payload)
        published.append(data)
        now = datetime.now(UTC)
        await admin_session.execute(
            text(
                "INSERT INTO commands (id, tenant_id, device_id, actuator, value, issued_at, "
                "ttl_seconds, published_at, acked_at, latency_ms, requested_by, source) "
                "VALUES (:id, :t, :d, :a, CAST(:v AS jsonb), :n, 30, :n, :n, 1, :u, :s)"
            ),
            {
                "id": data["command_id"],
                "t": data["tenant_id"],
                "d": data["device_id"],
                "a": data["actuator"],
                "v": json.dumps(data["value"]),
                "n": now,
                "u": data["requested_by"],
                "s": data["source"],
            },
        )
        await admin_session.commit()
        return 1

    return _publish


async def test_discovery_lists_actuators_and_sensors(
    client: httpx.AsyncClient, admin_session: AsyncSession
) -> None:
    s = await _setup(client, admin_session)
    body = await _send(client, s["token"], _directive("Alexa.Discovery", "Discover"))
    assert body["event"]["header"]["name"] == "Discover.Response"
    endpoints = {e["endpointId"]: e for e in body["event"]["payload"]["endpoints"]}
    d = s["device_id"]
    assert set(endpoints) == {f"{d}:fan", f"{d}:dimmer", f"{d}:valve", d}

    fan = endpoints[f"{d}:fan"]
    assert fan["friendlyName"] == "Greenhouse 1 Fan"
    assert fan["displayCategories"] == ["SWITCH"]
    assert "Alexa.PowerController" in [c["interface"] for c in fan["capabilities"]]

    valve = next(
        c
        for c in endpoints[f"{d}:valve"]["capabilities"]
        if c["interface"] == "Alexa.ModeController"
    )
    assert [m["value"] for m in valve["configuration"]["supportedModes"]] == [
        "valve.open",
        "valve.half",
        "valve.closed",
    ]
    # Every generated label in each supported locale.
    locales = {n["value"]["locale"] for n in valve["capabilityResources"]["friendlyNames"]}
    assert locales == {"en-US", "es-US", "es-MX"}

    sensors = endpoints[d]
    assert sensors["friendlyName"] == "Greenhouse 1"
    interfaces = [(c["interface"], c.get("instance")) for c in sensors["capabilities"]]
    assert ("Alexa.TemperatureSensor", None) in interfaces
    assert ("Alexa.RangeController", "humidity") in interfaces
    assert ("Alexa.ToggleController", "door") in interfaces


async def test_report_state_skips_stale_readings(
    client: httpx.AsyncClient, admin_session: AsyncSession
) -> None:
    s = await _setup(client, admin_session)
    body = await _send(client, s["token"], _directive("Alexa", "ReportState", s["device_id"]))
    assert body["event"]["header"]["name"] == "StateReport"
    assert body["event"]["header"]["correlationToken"] == "corr-1"
    props = {(p["namespace"], p.get("instance")): p["value"] for p in body["context"]["properties"]}
    assert props[("Alexa.TemperatureSensor", None)] == {"value": 27.5, "scale": "CELSIUS"}
    assert props[("Alexa.ToggleController", "door")] == "ON"
    assert ("Alexa.RangeController", "humidity") not in props
    assert props[("Alexa.EndpointHealth", None)] == {"value": "OK"}


async def test_turn_on_waits_for_ack_and_records_alexa(
    client: httpx.AsyncClient, admin_session: AsyncSession, _mock_redis_publish: AsyncMock
) -> None:
    s = await _setup(client, admin_session)
    published: list[Json] = []
    _mock_redis_publish.side_effect = _acking(admin_session, published)
    fan = f"{s['device_id']}:fan"

    body = await _send(client, s["token"], _directive("Alexa.PowerController", "TurnOn", fan))
    assert body["event"]["header"]["name"] == "Response"
    assert body["event"]["endpoint"]["endpointId"] == fan
    props = {p["name"]: p["value"] for p in body["context"]["properties"]}
    assert props["powerState"] == "ON"
    assert published[0]["value"] is True
    assert published[0]["source"] == "alexa"

    # The state Alexa reads back is the acknowledged one; the log says Alexa.
    state = await _send(client, s["token"], _directive("Alexa", "ReportState", fan))
    assert {p["name"]: p["value"] for p in state["context"]["properties"]}["powerState"] == "ON"
    log = await client.get(f"/devices/{s['device_id']}/commands", headers=s["headers"])
    assert log.json()[0]["source"] == "alexa"


async def test_set_mode_and_range(
    client: httpx.AsyncClient, admin_session: AsyncSession, _mock_redis_publish: AsyncMock
) -> None:
    s = await _setup(client, admin_session)
    published: list[Json] = []
    _mock_redis_publish.side_effect = _acking(admin_session, published)
    d = s["device_id"]

    body = await _send(
        client,
        s["token"],
        _directive("Alexa.ModeController", "SetMode", f"{d}:valve", mode="valve.half"),
    )
    assert body["event"]["header"]["name"] == "Response"
    assert published[-1]["value"] == "half"

    body = await _send(
        client,
        s["token"],
        _directive("Alexa.RangeController", "SetRangeValue", f"{d}:dimmer", rangeValue=40),
    )
    assert published[-1]["value"] == 40.0
    body = await _send(
        client,
        s["token"],
        _directive("Alexa.RangeController", "AdjustRangeValue", f"{d}:dimmer", rangeValueDelta=15),
    )
    assert published[-1]["value"] == 55.0

    body = await _send(
        client,
        s["token"],
        _directive("Alexa.RangeController", "SetRangeValue", f"{d}:dimmer", rangeValue=400),
    )
    assert body["event"]["payload"]["type"] == "VALUE_OUT_OF_RANGE"


async def test_offline_device_is_unreachable_and_gets_nothing(
    client: httpx.AsyncClient, admin_session: AsyncSession, _mock_redis_publish: AsyncMock
) -> None:
    s = await _setup(client, admin_session)
    await admin_session.execute(
        text("UPDATE devices SET last_status_online = false WHERE id = :id"),
        {"id": s["device_id"]},
    )
    await admin_session.commit()
    _mock_redis_publish.reset_mock()
    body = await _send(
        client,
        s["token"],
        _directive("Alexa.PowerController", "TurnOn", f"{s['device_id']}:fan"),
    )
    assert body["event"]["header"]["name"] == "ErrorResponse"
    assert body["event"]["payload"]["type"] == "ENDPOINT_UNREACHABLE"
    manual = [
        c
        for c in _mock_redis_publish.call_args_list
        if c.args[0] == commands_service.MANUAL_COMMAND_CHANNEL
    ]
    assert manual == []


async def test_no_ack_is_unreachable(
    client: httpx.AsyncClient, admin_session: AsyncSession
) -> None:
    s = await _setup(client, admin_session)
    body = await _send(
        client,
        s["token"],
        _directive("Alexa.PowerController", "TurnOff", f"{s['device_id']}:fan"),
    )
    assert body["event"]["payload"]["type"] == "ENDPOINT_UNREACHABLE"


async def test_unknown_endpoint_and_bad_token(
    client: httpx.AsyncClient, admin_session: AsyncSession
) -> None:
    s = await _setup(client, admin_session)
    body = await _send(
        client,
        s["token"],
        _directive("Alexa.PowerController", "TurnOn", f"{uuid.uuid4()}:fan"),
    )
    assert body["event"]["payload"]["type"] == "NO_SUCH_ENDPOINT"
    resp = await client.post(
        "/alexa/directive",
        json=_directive("Alexa.Discovery", "Discover"),
        headers={"authorization": "Bearer nope"},
    )
    assert resp.status_code == 401


# ---- PR 3: AcceptGrant + ChangeReports -----------------------------------


@pytest.fixture
def events_on(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, str]]:
    """ChangeReports on, with Login with Amazon faked: returns the forms sent."""
    monkeypatch.setattr(settings, "alexa_lwa_client_id", "amzn-client")
    monkeypatch.setattr(settings, "alexa_lwa_client_secret", SecretStr("amzn-secret"))
    forms: list[dict[str, str]] = []

    async def fake_lwa(http: Any, form: dict[str, str]) -> Json:
        forms.append(form)
        n = len(forms)
        return {"access_token": f"atk-{n}", "refresh_token": f"rtk-{n}", "expires_in": 3600}

    monkeypatch.setattr(alexa_events, "_lwa", fake_lwa)
    return forms


def _accept_grant(code: str = "amzn-code") -> Json:
    return {
        "directive": {
            "header": {
                "namespace": "Alexa.Authorization",
                "name": "AcceptGrant",
                "payloadVersion": "3",
                "messageId": "m",
            },
            "payload": {
                "grant": {"type": "OAuth2.AuthorizationCode", "code": code},
                "grantee": {"type": "BearerToken", "token": "x"},
            },
        }
    }


async def _tokens(admin_session: AsyncSession) -> list[Any]:
    rows = await admin_session.execute(
        text("SELECT grant_id, access_token, refresh_token FROM alexa_event_tokens")
    )
    return list(rows.all())


async def test_accept_grant_stores_event_tokens(
    client: httpx.AsyncClient, admin_session: AsyncSession, events_on: list[dict[str, str]]
) -> None:
    s = await _setup(client, admin_session)
    body = await _send(client, s["token"], _accept_grant())
    assert body["event"]["header"]["name"] == "AcceptGrant.Response"
    assert events_on[0] == {"grant_type": "authorization_code", "code": "amzn-code"}
    rows = await _tokens(admin_session)
    assert [(r.access_token, r.refresh_token) for r in rows] == [("atk-1", "rtk-1")]

    # Discovery now says actuator state is proactively reported.
    disc = await _send(client, s["token"], _directive("Alexa.Discovery", "Discover"))
    fan = next(e for e in disc["event"]["payload"]["endpoints"] if e["endpointId"].endswith(":fan"))
    power = next(c for c in fan["capabilities"] if c["interface"] == "Alexa.PowerController")
    assert power["properties"]["proactivelyReported"] is True


async def test_accept_grant_failure_and_off(
    client: httpx.AsyncClient, admin_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    s = await _setup(client, admin_session)
    # Off: acknowledged, nothing stored.
    body = await _send(client, s["token"], _accept_grant())
    assert body["event"]["header"]["name"] == "AcceptGrant.Response"
    assert await _tokens(admin_session) == []

    monkeypatch.setattr(settings, "alexa_lwa_client_id", "amzn-client")
    monkeypatch.setattr(settings, "alexa_lwa_client_secret", SecretStr("amzn-secret"))

    async def failing(http: Any, form: dict[str, str]) -> Json:
        raise alexa_events.AcceptGrantError("no")

    monkeypatch.setattr(alexa_events, "_lwa", failing)
    body = await _send(client, s["token"], _accept_grant())
    assert body["event"]["header"]["namespace"] == "Alexa.Authorization"
    assert body["event"]["payload"]["type"] == "ACCEPT_GRANT_FAILED"


async def _acked_command(
    admin_session: AsyncSession, s: Json, value: Any, *, source: str | None = None
) -> uuid.UUID:
    command_id = uuid.uuid4()
    now = datetime.now(UTC)
    await admin_session.execute(
        text(
            "INSERT INTO commands (id, tenant_id, device_id, actuator, value, issued_at, "
            "ttl_seconds, published_at, acked_at, latency_ms, source) "
            "VALUES (:id, :t, :d, 'fan', CAST(:v AS jsonb), :n, 30, :n, :n, 1, :s)"
        ),
        {
            "id": command_id,
            "t": s["tenant_id"],
            "d": s["device_id"],
            "v": json.dumps(value),
            "n": now,
            "s": source,
        },
    )
    await admin_session.commit()
    return command_id


def _gateway(statuses: list[int], sent: list[Json]) -> httpx.AsyncClient:
    def handler(request: httpx.Request) -> httpx.Response:
        sent.append({"auth": request.headers["authorization"], **json.loads(request.content)})
        return httpx.Response(statuses.pop(0) if statuses else 202)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_change_report_after_dashboard_command(
    client: httpx.AsyncClient,
    admin_session: AsyncSession,
    app_session_factory: async_sessionmaker[AsyncSession],
    events_on: list[dict[str, str]],
) -> None:
    s = await _setup(client, admin_session)
    await _send(client, s["token"], _accept_grant())
    command_id = await _acked_command(admin_session, s, True)
    sent: list[Json] = []
    async with _gateway([], sent) as http:
        count = await alexa_events.report_ack(
            app_session_factory, http, uuid.UUID(s["tenant_id"]), command_id
        )
    assert count == 1
    event = sent[0]["event"]
    assert sent[0]["auth"] == "Bearer atk-1"
    assert event["header"]["name"] == "ChangeReport"
    assert event["endpoint"]["endpointId"] == f"{s['device_id']}:fan"
    change = event["payload"]["change"]
    assert change["cause"]["type"] == "APP_INTERACTION"
    assert change["properties"][0]["value"] == "ON"


async def test_no_change_report_for_alexas_own_command(
    client: httpx.AsyncClient,
    admin_session: AsyncSession,
    app_session_factory: async_sessionmaker[AsyncSession],
    events_on: list[dict[str, str]],
) -> None:
    s = await _setup(client, admin_session)
    await _send(client, s["token"], _accept_grant())
    command_id = await _acked_command(admin_session, s, True, source="alexa")
    sent: list[Json] = []
    async with _gateway([], sent) as http:
        assert (
            await alexa_events.report_ack(
                app_session_factory, http, uuid.UUID(s["tenant_id"]), command_id
            )
            == 0
        )
    assert sent == []


async def test_expired_token_refreshes_and_403_forgets(
    client: httpx.AsyncClient,
    admin_session: AsyncSession,
    app_session_factory: async_sessionmaker[AsyncSession],
    events_on: list[dict[str, str]],
) -> None:
    s = await _setup(client, admin_session)
    await _send(client, s["token"], _accept_grant())
    tenant = uuid.UUID(s["tenant_id"])

    sent: list[Json] = []
    async with _gateway([401, 202], sent) as http:
        await alexa_events.report_ack(
            app_session_factory, http, tenant, await _acked_command(admin_session, s, False)
        )
    assert [m["auth"] for m in sent] == ["Bearer atk-1", "Bearer atk-2"]
    assert events_on[-1] == {"grant_type": "refresh_token", "refresh_token": "rtk-1"}
    assert [r.access_token for r in await _tokens(admin_session)] == ["atk-2"]

    async with _gateway([403], []) as http:
        await alexa_events.report_ack(
            app_session_factory, http, tenant, await _acked_command(admin_session, s, True)
        )
    assert await _tokens(admin_session) == []


async def test_revoked_link_gets_no_change_reports(
    client: httpx.AsyncClient,
    admin_session: AsyncSession,
    app_session_factory: async_sessionmaker[AsyncSession],
    events_on: list[dict[str, str]],
) -> None:
    s = await _setup(client, admin_session)
    await _send(client, s["token"], _accept_grant())
    await admin_session.execute(text("UPDATE oauth_grants SET revoked_at = now()"))
    await admin_session.commit()
    sent: list[Json] = []
    async with _gateway([], sent) as http:
        await alexa_events.report_ack(
            app_session_factory,
            http,
            uuid.UUID(s["tenant_id"]),
            await _acked_command(admin_session, s, True),
        )
    assert sent == []


# ---- PR 6: the Custom model ("Alexa, ask IO Driven …") --------------------


def _custom(
    request_type: str,
    *,
    intent: str | None = None,
    query: str | None = None,
    locale: str = "en-US",
    attributes: Json | None = None,
) -> Json:
    request: Json = {"type": request_type, "requestId": "req-1", "locale": locale}
    if intent:
        request["intent"] = {
            "name": intent,
            "slots": {"query": {"name": "query", "value": query}} if query else {},
        }
    return {
        "version": "1.0",
        "session": {"new": False, "sessionId": "s", "attributes": attributes or {}},
        "context": {"System": {"apiEndpoint": "https://evil.example.com", "apiAccessToken": "t"}},
        "request": request,
    }


async def _voice(client: httpx.AsyncClient, token: str, body: Json) -> Json:
    resp = await client.post(
        "/alexa/assistant", json=body, headers={"authorization": f"Bearer {token}"}
    )
    assert resp.status_code == 200, resp.text
    result: Json = resp.json()
    return result


def _speech(body: Json) -> str:
    return str(body["response"]["outputSpeech"]["text"])


@pytest.fixture
def voice_claude(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    """The assistant on, with Claude scripted: append BetaMessages to the list."""
    from anthropic.types.beta import BetaMessage

    from app.assistant import service as assistant_service

    monkeypatch.setattr(settings, "anthropic_api_key", SecretStr("sk-test"))
    script: list[Any] = []
    seen: list[Json] = []

    async def fake(messages: list[Json], effort: str) -> BetaMessage:
        seen.append({"messages": json.loads(json.dumps(messages)), "effort": effort})
        item = script.pop(0)
        return BetaMessage.model_validate(
            {
                "id": "msg_1",
                "type": "message",
                "role": "assistant",
                "model": "claude-sonnet-5-5",
                "content": item["content"],
                "stop_reason": item["stop"],
                "stop_sequence": None,
                "usage": {"input_tokens": 10, "output_tokens": 5},
            }
        )

    monkeypatch.setattr(assistant_service, "_create", fake)
    script.append(seen)  # script[0] is the request log; replies follow
    return script


def _reply(text_: str) -> Json:
    return {"content": [{"type": "text", "text": text_}], "stop": "end_turn"}


def _tool(name: str, **args: Any) -> Json:
    return {
        "content": [
            {"type": "tool_use", "id": f"toolu_{uuid.uuid4().hex[:6]}", "name": name, "input": args}
        ],
        "stop": "tool_use",
    }


async def test_voice_launch_and_question(
    client: httpx.AsyncClient, admin_session: AsyncSession, voice_claude: list[Any]
) -> None:
    s = await _setup(client, admin_session)
    seen = voice_claude.pop(0)
    launch = await _voice(client, s["token"], _custom("LaunchRequest"))
    assert _speech(launch) == "What would you like to know about Farm?"
    assert launch["response"]["shouldEndSession"] is False

    voice_claude.append(_reply("It's 27.5 degrees in Greenhouse 1."))
    body = await _voice(
        client,
        s["token"],
        _custom("IntentRequest", intent="AskHowIntent", query="warm is greenhouse one"),
    )
    assert _speech(body) == "It's 27.5 degrees in Greenhouse 1."
    assert body["sessionAttributes"]["conversation_id"]
    asked = seen[0]["messages"][0]["content"]
    assert asked[1]["text"] == "how warm is greenhouse one"
    assert "Channel: voice" in asked[0]["text"]
    assert seen[0]["effort"] == "low"


async def test_voice_command_needs_a_yes(
    client: httpx.AsyncClient,
    admin_session: AsyncSession,
    voice_claude: list[Any],
    _mock_redis_publish: AsyncMock,
) -> None:
    s = await _setup(client, admin_session)
    voice_claude.pop(0)
    published: list[Json] = []
    _mock_redis_publish.side_effect = _acking(admin_session, published)

    voice_claude += [
        _tool("request_actuator_command", device_id=s["device_id"], actuator="fan", value="on"),
        _reply("¿Enciendo el ventilador de Greenhouse 1?"),
    ]
    body = await _voice(
        client,
        s["token"],
        _custom("IntentRequest", intent="AskTurnOnIntent", query="el ventilador", locale="es-MX"),
    )
    attributes = body["sessionAttributes"]
    assert attributes["pending_action"]
    assert published == []

    yes = await _voice(
        client,
        s["token"],
        _custom("IntentRequest", intent="AMAZON.YesIntent", locale="es-MX", attributes=attributes),
    )
    assert _speech(yes) == "Listo. ¿Algo más?"
    assert published[0]["source"] == "assistant"
    assert "pending_action" not in yes["sessionAttributes"]


async def test_voice_no_cancels(
    client: httpx.AsyncClient, admin_session: AsyncSession, voice_claude: list[Any]
) -> None:
    s = await _setup(client, admin_session)
    voice_claude.pop(0)
    voice_claude += [
        _tool("request_actuator_command", device_id=s["device_id"], actuator="fan", value="off"),
        _reply("Turn off Greenhouse 1 Fan?"),
    ]
    body = await _voice(
        client, s["token"], _custom("IntentRequest", intent="AskTurnOffIntent", query="the fan")
    )
    no = await _voice(
        client,
        s["token"],
        _custom("IntentRequest", intent="AMAZON.NoIntent", attributes=body["sessionAttributes"]),
    )
    assert _speech(no).startswith("Okay, I won't change it.")


async def test_voice_assistant_off_is_spoken(
    client: httpx.AsyncClient, admin_session: AsyncSession
) -> None:
    s = await _setup(client, admin_session)
    body = await _voice(
        client, s["token"], _custom("IntentRequest", intent="AskWhatIntent", query="is the temp")
    )
    assert "isn't switched on" in _speech(body)
    assert body["response"]["shouldEndSession"] is True
