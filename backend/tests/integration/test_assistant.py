"""The assistant (app.assistant): tool loop, conversation memory, command
proposals and confirmation, roles and quota, with Claude replaced by a
scripted fake (no network, no cost) and the real app, Postgres and RLS.
"""

import json
import uuid
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock

import httpx
import pytest
from anthropic.types.beta import BetaMessage
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.assistant import service as assistant_service
from app.commands import service as commands_service
from app.config import settings

Json = dict[str, Any]


def _message(content: list[Json], stop_reason: str) -> BetaMessage:
    return BetaMessage.model_validate(
        {
            "id": f"msg_{uuid.uuid4().hex[:8]}",
            "type": "message",
            "role": "assistant",
            "model": "claude-sonnet-5-5",
            "content": content,
            "stop_reason": stop_reason,
            "stop_sequence": None,
            "usage": {"input_tokens": 100, "output_tokens": 20, "cache_read_input_tokens": 50},
        }
    )


def tool_call(name: str, **args: Any) -> BetaMessage:
    return _message(
        [{"type": "tool_use", "id": f"toolu_{uuid.uuid4().hex[:8]}", "name": name, "input": args}],
        "tool_use",
    )


def say(text_: str) -> BetaMessage:
    return _message([{"type": "text", "text": text_}], "end_turn")


class FakeClaude:
    """Replays scripted responses and records every request's messages."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.script: list[BetaMessage] = []
        self.requests: list[list[Json]] = []
        monkeypatch.setattr(assistant_service, "_create", self._create)

    async def _create(self, messages: list[Json], effort: str) -> BetaMessage:
        self.requests.append(json.loads(json.dumps(messages)))
        return self.script.pop(0)

    def last_tool_result(self) -> Any:
        block = self.requests[-1][-1]["content"][0]
        assert block["type"] == "tool_result"
        return block


@pytest.fixture
def claude(monkeypatch: pytest.MonkeyPatch) -> FakeClaude:
    monkeypatch.setattr(settings, "anthropic_api_key", SecretStr("sk-test"))
    return FakeClaude(monkeypatch)


async def _setup(
    client: httpx.AsyncClient, admin_session: AsyncSession, email: str = "a@example.com"
) -> Json:
    reg = (
        await client.post(
            "/auth/register",
            json={"email": email, "password": "hunter2hunter2", "tenant_name": "Farm"},
        )
    ).json()
    tenant_id = reg["memberships"][0]["tenant_id"]
    headers = {"authorization": f"Bearer {reg['access_token']}", "x-tenant-id": tenant_id}
    entry = await client.post(
        "/catalog",
        json={
            "name": "Box",
            "metrics": [{"name": "Temperature", "key": "temperature", "unit": "°C"}],
            "actuators": [{"name": "Fan", "key": "fan"}],
        },
        headers=headers,
    )
    device = await client.post(
        "/devices",
        json={"name": "Greenhouse 1", "catalog_entry_id": entry.json()["id"]},
        headers=headers,
    )
    device_id = device.json()["device"]["id"]
    await admin_session.execute(
        text("UPDATE devices SET last_status_online = true WHERE id = :id"), {"id": device_id}
    )
    await admin_session.execute(
        text(
            "INSERT INTO device_metric_health "
            "(id, tenant_id, device_id, metric, last_value, last_seen_at, updated_at) "
            "VALUES (:id, :t, :d, 'temperature', 24.5, now(), now())"
        ),
        {"id": uuid.uuid4(), "t": tenant_id, "d": device_id},
    )
    await admin_session.commit()
    return {"headers": headers, "tenant_id": tenant_id, "device_id": device_id}


async def test_off_without_api_key(client: httpx.AsyncClient, admin_session: AsyncSession) -> None:
    s = await _setup(client, admin_session)
    resp = await client.post("/assistant/ask", json={"question": "hi"}, headers=s["headers"])
    assert resp.status_code == 503
    status_ = await client.get("/assistant/status", headers=s["headers"])
    assert status_.json()["enabled"] is False


async def test_answers_from_tools_and_remembers(
    client: httpx.AsyncClient, admin_session: AsyncSession, claude: FakeClaude
) -> None:
    s = await _setup(client, admin_session)
    claude.script = [tool_call("list_devices"), say("Greenhouse 1 is at 24.5 °C.")]
    resp = await client.post(
        "/assistant/ask",
        json={"question": "How warm is it?"},
        headers={**s["headers"], "accept-language": "es"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["answer"] == "Greenhouse 1 is at 24.5 °C."
    assert body["pending_action"] is None

    first_user = claude.requests[0][0]["content"]
    assert "Language: Spanish" in first_user[0]["text"]
    assert first_user[1]["text"] == "How warm is it?"
    devices = json.loads(claude.last_tool_result()["content"])
    assert devices[0]["name"] == "Greenhouse 1"
    assert devices[0]["sensors"][0]["value"] == 24.5
    assert devices[0]["actuators"][0]["key"] == "fan"

    # The next question continues the same conversation.
    claude.script = [say("Still 24.5 °C.")]
    again = await client.post(
        "/assistant/ask",
        json={"question": "And now?", "conversation_id": body["conversation_id"]},
        headers=s["headers"],
    )
    assert again.json()["conversation_id"] == body["conversation_id"]
    assert len(claude.requests[-1]) == 5  # user, assistant, tool result, assistant, user

    status_ = await client.get("/assistant/status", headers=s["headers"])
    assert status_.json()["used_this_month"] == 2


async def test_command_is_proposed_then_confirmed(
    client: httpx.AsyncClient,
    admin_session: AsyncSession,
    claude: FakeClaude,
    _mock_redis_publish: AsyncMock,
) -> None:
    s = await _setup(client, admin_session)
    published: list[Json] = []

    async def _ack(channel: str, payload: str) -> int:
        if channel != commands_service.MANUAL_COMMAND_CHANNEL:
            return 0
        data = json.loads(payload)
        published.append(data)
        now = datetime.now(UTC)
        await admin_session.execute(
            text(
                "INSERT INTO commands (id, tenant_id, device_id, actuator, value, issued_at, "
                "ttl_seconds, published_at, acked_at, latency_ms, source) VALUES "
                "(:id, :t, :d, :a, CAST(:v AS jsonb), :n, 30, :n, :n, 1, :s)"
            ),
            {
                "id": data["command_id"],
                "t": data["tenant_id"],
                "d": data["device_id"],
                "a": data["actuator"],
                "v": json.dumps(data["value"]),
                "n": now,
                "s": data["source"],
            },
        )
        await admin_session.commit()
        return 1

    _mock_redis_publish.side_effect = _ack
    claude.script = [
        tool_call("request_actuator_command", device_id=s["device_id"], actuator="fan", value="on"),
        say("I'll turn on Greenhouse 1 Fan. Confirm?"),
    ]
    resp = await client.post(
        "/assistant/ask", json={"question": "Turn on the fan"}, headers=s["headers"]
    )
    body = resp.json()
    assert body["pending_action"]["summary"] == "Greenhouse 1 Fan → on"
    assert published == []  # nothing sent before the person confirms

    action = body["pending_action"]["id"]
    confirm = await client.post(
        f"/assistant/actions/{action}/confirm",
        json={"conversation_id": body["conversation_id"]},
        headers=s["headers"],
    )
    assert confirm.status_code == 200, confirm.text
    assert confirm.json()["outcome"] == "acked"
    assert published[0]["value"] is True
    assert published[0]["source"] == "assistant"

    # Used once only.
    again = await client.post(f"/assistant/actions/{action}/confirm", json={}, headers=s["headers"])
    assert again.status_code == 404


async def test_viewer_gets_no_commands(
    client: httpx.AsyncClient, admin_session: AsyncSession, claude: FakeClaude
) -> None:
    s = await _setup(client, admin_session)
    viewer = (
        await client.post(
            "/auth/register",
            json={"email": "v@example.com", "password": "hunter2hunter2", "tenant_name": "Own"},
        )
    ).json()
    me = await client.get("/auth/me", headers={"authorization": f"Bearer {viewer['access_token']}"})
    await admin_session.execute(
        text(
            "INSERT INTO tenant_memberships (id, tenant_id, user_id, role) "
            "VALUES (:id, :t, :u, 'viewer')"
        ),
        {"id": uuid.uuid4(), "t": s["tenant_id"], "u": me.json()["id"]},
    )
    await admin_session.commit()
    headers = {"authorization": f"Bearer {viewer['access_token']}", "x-tenant-id": s["tenant_id"]}

    claude.script = [
        tool_call("request_actuator_command", device_id=s["device_id"], actuator="fan", value="on"),
        say("Only owners and admins can switch devices."),
    ]
    resp = await client.post("/assistant/ask", json={"question": "Fan on"}, headers=headers)
    assert resp.json()["pending_action"] is None
    result = claude.last_tool_result()
    assert result["is_error"] is True
    assert "owners and admins" in result["content"]
    confirm = await client.post("/assistant/actions/x/confirm", json={}, headers=headers)
    assert confirm.status_code == 403


async def test_bad_tool_input_is_reported_to_the_model(
    client: httpx.AsyncClient, admin_session: AsyncSession, claude: FakeClaude
) -> None:
    s = await _setup(client, admin_session)
    claude.script = [
        tool_call(
            "request_actuator_command", device_id=s["device_id"], actuator="fan", value="max"
        ),
        say("Use on or off."),
    ]
    await client.post("/assistant/ask", json={"question": "Fan max"}, headers=s["headers"])
    assert claude.last_tool_result()["content"] == "Use on or off for this actuator."


async def test_monthly_quota(
    client: httpx.AsyncClient,
    admin_session: AsyncSession,
    claude: FakeClaude,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    s = await _setup(client, admin_session)
    monkeypatch.setattr(settings, "assistant_monthly_limit", 1)
    claude.script = [say("Hello.")]
    assert (
        await client.post("/assistant/ask", json={"question": "hi"}, headers=s["headers"])
    ).status_code == 200
    resp = await client.post("/assistant/ask", json={"question": "hi"}, headers=s["headers"])
    assert resp.status_code == 429


async def test_suggest_rule_links_to_the_editor(
    client: httpx.AsyncClient, admin_session: AsyncSession, claude: FakeClaude
) -> None:
    s = await _setup(client, admin_session)
    d = s["device_id"]
    claude.script = [
        tool_call(
            "suggest_rule",
            recipe="too-hot",
            device_id=d,
            metric="temperature",
            actuator_device_id=d,
            actuator="fan",
            threshold="28",
        ),
        say("Open it to review and save."),
    ]
    resp = await client.post(
        "/assistant/ask", json={"question": "Fan on above 28"}, headers=s["headers"]
    )
    assert resp.json()["rule_link"] == (
        f"/rules/new?recipe=too-hot&device={d}&metric=temperature"
        f"&actuatorDevice={d}&actuator=fan&value=28"
    )

    claude.script = [
        tool_call(
            "suggest_rule",
            recipe="reading-high",
            device_id=d,
            metric="pressure",
            actuator_device_id="",
            actuator="",
            threshold="",
        ),
        say("That device has no pressure sensor."),
    ]
    resp = await client.post("/assistant/ask", json={"question": "Alert"}, headers=s["headers"])
    assert resp.json()["rule_link"] is None
    assert claude.last_tool_result()["is_error"] is True
