"""Integration tests for app.rules.service.evaluate_and_dispatch and
app.commands.service — against the real iot_test Postgres, with a mocked
aiomqtt.Client (no real broker in tests, same approach test_ingestion.py
used for Redis).
"""

import json
import uuid
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import worker
from app.commands import service as commands_service
from app.commands.models import Command
from app.notifications.models import Notification
from app.rules import service as rules_service
from app.rules.models import ActionExecution, Rule, RuleExecution
from app.tenants.models import Tenant


async def _register(client: httpx.AsyncClient, email: str, tenant_name: str) -> dict[str, Any]:
    resp = await client.post(
        "/auth/register",
        json={"email": email, "password": "hunter2hunter2", "tenant_name": tenant_name},
    )
    assert resp.status_code == 201
    result: dict[str, Any] = resp.json()
    return result


def _auth_headers(body: dict[str, Any], tenant_id: str) -> dict[str, str]:
    return {"authorization": f"Bearer {body['access_token']}", "x-tenant-id": tenant_id}


async def _create_device(client: httpx.AsyncClient, headers: dict[str, str]) -> dict[str, Any]:
    catalog_entry_id = (await client.get("/catalog", headers=headers)).json()[0]["id"]
    resp = await client.post(
        "/devices", json={"name": "Sensor 1", "catalog_entry_id": catalog_entry_id}, headers=headers
    )
    assert resp.status_code == 201
    result: dict[str, Any] = resp.json()
    return result


async def _create_rule(
    client: httpx.AsyncClient, headers: dict[str, str], device_id: str, **overrides: Any
) -> dict[str, Any]:
    body = {
        "condition": {
            "kind": "leaf",
            "metric": "temperature",
            "operator": ">",
            "rhs": {"source": "static", "value": 30.0},
        },
        "action": {"type": "actuator_command", "actuator": "fan1", "value": True},
        **overrides,
    }
    resp = await client.post(f"/devices/{device_id}/rules", json=body, headers=headers)
    assert resp.status_code == 201
    result: dict[str, Any] = resp.json()
    return result


async def _tenant_slug(admin_session: AsyncSession, tenant_id: str) -> str:
    result = await admin_session.execute(
        select(Tenant.slug).where(Tenant.id == uuid.UUID(tenant_id))
    )
    return result.scalar_one()


@pytest.fixture
def mock_mqtt_client() -> AsyncMock:
    return AsyncMock()


async def test_evaluate_and_dispatch_fires_actuator_command(
    client: httpx.AsyncClient,
    app_session_factory: async_sessionmaker[AsyncSession],
    admin_session: AsyncSession,
    mock_mqtt_client: AsyncMock,
) -> None:
    owner = await _register(client, "owner1@example.com", "Acme1")
    tenant_id = owner["memberships"][0]["tenant_id"]
    headers = _auth_headers(owner, tenant_id)
    device = await _create_device(client, headers)
    device_id = device["device"]["id"]
    device_slug = device["device"]["slug"]
    await _create_rule(client, headers, device_id)

    await rules_service.load_rule_cache(app_session_factory)
    tenant_slug = await _tenant_slug(admin_session, tenant_id)

    await rules_service.evaluate_and_dispatch(
        mock_mqtt_client,
        app_session_factory,
        uuid.UUID(tenant_id),
        uuid.UUID(device_id),
        tenant_slug,
        device_slug,
        "temperature",
        35.0,
        datetime.now(UTC),
    )

    assert mock_mqtt_client.publish.call_count == 2
    cmd_call, state_call = mock_mqtt_client.publish.call_args_list
    assert cmd_call.args[0] == f"{tenant_slug}/{device_slug}/cmd/fan1"
    assert cmd_call.kwargs["qos"] == 1
    assert state_call.args[0] == f"{tenant_slug}/{device_slug}/state/fan1"
    assert state_call.kwargs.get("retain") is True

    result = await admin_session.execute(
        select(Command).where(Command.device_id == uuid.UUID(device_id))
    )
    command = result.scalar_one()
    assert command.actuator == "fan1"
    assert command.value is True
    assert command.latency_ms >= 0
    assert command.acked_at is None

    # A notification row is written for every firing, not only
    # notification-typed actions (see test_notification_action_creates_notification_row).
    notification_result = await admin_session.execute(
        select(Notification).where(Notification.device_id == uuid.UUID(device_id))
    )
    notification = notification_result.scalar_one()
    assert "temperature" in notification.message
    assert notification.read_at is None

    execution_result = await admin_session.execute(
        select(RuleExecution).where(RuleExecution.device_id == uuid.UUID(device_id))
    )
    execution = execution_result.scalar_one()
    assert execution.metric == "temperature"
    assert execution.value == 35.0
    assert "temperature" in execution.summary

    action_result = await admin_session.execute(
        select(ActionExecution).where(ActionExecution.rule_execution_id == execution.id)
    )
    actions = {a.action_type: a for a in action_result.scalars().all()}
    assert actions["actuator_command"].status == "success"
    assert actions["actuator_command"].command_id == command.id
    assert actions["notification"].status == "success"
    assert actions["notification"].action_index is None


async def test_and_condition_fires_only_once_both_metrics_satisfied(
    client: httpx.AsyncClient,
    app_session_factory: async_sessionmaker[AsyncSession],
    admin_session: AsyncSession,
    mock_mqtt_client: AsyncMock,
) -> None:
    """The multi-metric risk area, exercised end to end: a message for one
    metric alone must not fire an AND rule; only once the *other* metric's
    last cached value (from an earlier message, on a separate MQTT topic)
    also satisfies its predicate does the combined condition fire.
    """
    owner = await _register(client, "ownerAnd@example.com", "AcmeAnd")
    tenant_id = owner["memberships"][0]["tenant_id"]
    headers = _auth_headers(owner, tenant_id)
    device = await _create_device(client, headers)
    device_id = device["device"]["id"]
    device_slug = device["device"]["slug"]
    await _create_rule(
        client,
        headers,
        device_id,
        condition={
            "kind": "group",
            "op": "AND",
            "predicates": [
                {
                    "kind": "leaf",
                    "metric": "temperature",
                    "operator": ">",
                    "rhs": {"source": "static", "value": 30.0},
                },
                {
                    "kind": "leaf",
                    "metric": "humidity",
                    "operator": "<",
                    "rhs": {"source": "static", "value": 40.0},
                },
            ],
        },
    )

    await rules_service.load_rule_cache(app_session_factory)
    tenant_slug = await _tenant_slug(admin_session, tenant_id)

    # Only temperature satisfied so far — humidity has never been reported.
    await rules_service.evaluate_and_dispatch(
        mock_mqtt_client,
        app_session_factory,
        uuid.UUID(tenant_id),
        uuid.UUID(device_id),
        tenant_slug,
        device_slug,
        "temperature",
        35.0,
        datetime.now(UTC),
    )
    mock_mqtt_client.publish.assert_not_called()

    # A separate message, on humidity's own topic, satisfies the second
    # predicate — the rule must fire now, reading temperature's value from
    # the in-memory cache rather than this message's own payload.
    await rules_service.evaluate_and_dispatch(
        mock_mqtt_client,
        app_session_factory,
        uuid.UUID(tenant_id),
        uuid.UUID(device_id),
        tenant_slug,
        device_slug,
        "humidity",
        35.0,
        datetime.now(UTC),
    )
    assert mock_mqtt_client.publish.call_count == 2
    cmd_call = mock_mqtt_client.publish.call_args_list[0]
    assert cmd_call.args[0] == f"{tenant_slug}/{device_slug}/cmd/fan1"


async def test_dispatch_command_and_record_ack(
    client: httpx.AsyncClient,
    app_session_factory: async_sessionmaker[AsyncSession],
    admin_session: AsyncSession,
    mock_mqtt_client: AsyncMock,
) -> None:
    owner = await _register(client, "owner2@example.com", "Acme2")
    tenant_id = uuid.UUID(owner["memberships"][0]["tenant_id"])
    headers = _auth_headers(owner, str(tenant_id))
    device = await _create_device(client, headers)
    device_id = uuid.UUID(device["device"]["id"])
    device_slug = device["device"]["slug"]
    tenant_slug = await _tenant_slug(admin_session, str(tenant_id))
    rule = await _create_rule(client, headers, str(device_id))
    rule_id = uuid.UUID(rule["id"])

    await commands_service.dispatch_command(
        mock_mqtt_client,
        app_session_factory,
        tenant_id,
        device_id,
        rule_id,
        datetime.now(UTC),
        tenant_slug,
        device_slug,
        actuator="fan1",
        value=True,
    )

    result = await admin_session.execute(select(Command).where(Command.device_id == device_id))
    command = result.scalar_one()
    assert command.acked_at is None

    await commands_service.record_ack(app_session_factory, tenant_id, device_id, command.id)

    await admin_session.refresh(command)
    assert command.acked_at is not None


async def test_webhook_action_deferred_then_posts_to_url(
    client: httpx.AsyncClient,
    app_session_factory: async_sessionmaker[AsyncSession],
    admin_session: AsyncSession,
    mock_mqtt_client: AsyncMock,
    monkeypatch: pytest.MonkeyPatch,
    deferred_actions: Any,
) -> None:
    owner = await _register(client, "owner3@example.com", "Acme3")
    tenant_id = owner["memberships"][0]["tenant_id"]
    headers = _auth_headers(owner, tenant_id)
    device = await _create_device(client, headers)
    device_id = device["device"]["id"]
    device_slug = device["device"]["slug"]
    await _create_rule(
        client,
        headers,
        device_id,
        action={"type": "webhook", "url": "https://example.com/hook", "body": {"foo": "bar"}},
    )
    await rules_service.load_rule_cache(app_session_factory)
    tenant_slug = await _tenant_slug(admin_session, tenant_id)

    mock_post = AsyncMock()
    mock_post.return_value.status_code = 200
    monkeypatch.setattr(httpx.AsyncClient, "post", mock_post)

    await rules_service.evaluate_and_dispatch(
        mock_mqtt_client,
        app_session_factory,
        uuid.UUID(tenant_id),
        uuid.UUID(device_id),
        tenant_slug,
        device_slug,
        "temperature",
        35.0,
        datetime.now(UTC),
    )

    # Webhook is deferred — not touched on the hot path.
    mock_post.assert_not_awaited()
    assert len(deferred_actions.pending) == 1
    mock_mqtt_client.publish.assert_not_called()

    await deferred_actions.drain()

    mock_post.assert_awaited_once()
    assert mock_post.call_args.args[0] == "https://example.com/hook"
    assert json.loads(mock_post.call_args.kwargs["content"]) == {"foo": "bar"}
    sent_headers = mock_post.call_args.kwargs["headers"]
    assert sent_headers["X-IODriven-Event"] == "fired"
    assert sent_headers["X-IODriven-Device-Id"] == device_id
    assert "X-IODriven-Signature" not in sent_headers  # no secret yet

    execution_result = await admin_session.execute(
        select(RuleExecution).where(RuleExecution.device_id == uuid.UUID(device_id))
    )
    execution = execution_result.scalar_one()
    action_result = await admin_session.execute(
        select(ActionExecution).where(
            ActionExecution.rule_execution_id == execution.id,
            ActionExecution.action_type == "webhook",
        )
    )
    webhook_action = action_result.scalar_one()
    assert webhook_action.status == "success"
    assert webhook_action.detail is not None
    assert webhook_action.detail["status_code"] == 200
    assert webhook_action.detail["attempts"] == 1


async def _create_device_with_fan(
    client: httpx.AsyncClient, headers: dict[str, str]
) -> dict[str, Any]:
    entry = await client.post(
        "/catalog",
        json={"name": "Fan box", "actuators": [{"name": "Fan", "key": "fan1"}]},
        headers=headers,
    )
    assert entry.status_code == 201
    resp = await client.post(
        "/devices", json={"name": "Bay 9", "catalog_entry_id": entry.json()["id"]}, headers=headers
    )
    assert resp.status_code == 201
    result: dict[str, Any] = resp.json()
    return result


async def test_manual_command_to_an_actuator_the_device_lacks_is_refused(
    client: httpx.AsyncClient, _mock_redis_publish: AsyncMock
) -> None:
    owner = await _register(client, "owner9b@example.com", "Acme9b")
    headers = _auth_headers(owner, owner["memberships"][0]["tenant_id"])
    device = await _create_device_with_fan(client, headers)

    _mock_redis_publish.reset_mock()
    resp = await client.post(
        f"/devices/{device['device']['id']}/commands",
        json={"actuator": "pump", "value": True},
        headers=headers,
    )

    assert resp.status_code == 422
    assert all(
        c.args[0] != commands_service.MANUAL_COMMAND_CHANNEL
        for c in _mock_redis_publish.call_args_list
    )


@pytest.mark.parametrize("name", ["fan/1", "fan+", "#", "fan\x00"])
async def test_manual_command_with_a_topic_breaking_name_is_refused(
    client: httpx.AsyncClient, name: str
) -> None:
    owner = await _register(client, f"owner9c{abs(hash(name))}@example.com", "Acme9c")
    headers = _auth_headers(owner, owner["memberships"][0]["tenant_id"])
    device = await _create_device_with_fan(client, headers)

    resp = await client.post(
        f"/devices/{device['device']['id']}/commands",
        json={"actuator": name, "value": True},
        headers=headers,
    )

    assert resp.status_code == 422


async def test_dispatch_refuses_an_actuator_name_saved_before_validation() -> None:
    client = AsyncMock()

    with pytest.raises(commands_service.InvalidActuatorError):
        await commands_service.dispatch_command(
            client,
            AsyncMock(),
            uuid.uuid4(),
            uuid.uuid4(),
            None,
            datetime.now(UTC),
            "acme",
            "bay1",
            actuator="fan/+",
            value=True,
        )

    client.publish.assert_not_awaited()


async def test_manual_command_publishes_request_as_admin(
    client: httpx.AsyncClient,
    _mock_redis_publish: AsyncMock,
) -> None:
    owner = await _register(client, "owner9@example.com", "Acme9")
    tenant_id = owner["memberships"][0]["tenant_id"]
    headers = _auth_headers(owner, tenant_id)
    device = await _create_device_with_fan(client, headers)
    device_id = device["device"]["id"]
    device_slug = device["device"]["slug"]

    _mock_redis_publish.reset_mock()  # ignore the register/create-device config-publish calls
    resp = await client.post(
        f"/devices/{device_id}/commands",
        json={"actuator": "fan1", "value": True},
        headers=headers,
    )
    assert resp.status_code == 202

    manual_calls = [
        c
        for c in _mock_redis_publish.call_args_list
        if c.args[0] == commands_service.MANUAL_COMMAND_CHANNEL
    ]
    assert len(manual_calls) == 1
    data = json.loads(manual_calls[0].args[1])
    assert data["device_id"] == device_id
    assert data["device_slug"] == device_slug
    assert data["actuator"] == "fan1"
    assert data["value"] is True


async def test_manual_command_viewer_forbidden(client: httpx.AsyncClient) -> None:
    owner = await _register(client, "owner10@example.com", "Acme10")
    tenant_id = owner["memberships"][0]["tenant_id"]
    owner_headers = _auth_headers(owner, tenant_id)
    device = await _create_device(client, owner_headers)

    viewer = await _register(client, "viewer10@example.com", "ViewerOwnTenant10")
    await client.post(
        "/tenants/members",
        json={"email": "viewer10@example.com", "role": "viewer"},
        headers=owner_headers,
    )
    viewer_headers = _auth_headers(viewer, tenant_id)

    resp = await client.post(
        f"/devices/{device['device']['id']}/commands",
        json={"actuator": "fan1", "value": True},
        headers=viewer_headers,
    )
    assert resp.status_code == 403


async def test_manual_command_disabled_device_conflict(client: httpx.AsyncClient) -> None:
    owner = await _register(client, "owner11@example.com", "Acme11")
    tenant_id = owner["memberships"][0]["tenant_id"]
    headers = _auth_headers(owner, tenant_id)
    device = await _create_device(client, headers)
    device_id = device["device"]["id"]

    await client.patch(f"/devices/{device_id}", json={"status": "disabled"}, headers=headers)

    resp = await client.post(
        f"/devices/{device_id}/commands",
        json={"actuator": "fan1", "value": True},
        headers=headers,
    )
    assert resp.status_code == 409


async def test_manual_command_loop_dispatches_with_no_rule(
    app_session_factory: async_sessionmaker[AsyncSession],
    admin_session: AsyncSession,
    client: httpx.AsyncClient,
    mock_mqtt_client: AsyncMock,
) -> None:
    owner = await _register(client, "owner12@example.com", "Acme12")
    tenant_id = owner["memberships"][0]["tenant_id"]
    headers = _auth_headers(owner, tenant_id)
    device = await _create_device(client, headers)
    device_id = device["device"]["id"]
    device_slug = device["device"]["slug"]
    tenant_slug = await _tenant_slug(admin_session, tenant_id)

    raw = json.dumps(
        {
            "tenant_id": tenant_id,
            "device_id": device_id,
            "tenant_slug": tenant_slug,
            "device_slug": device_slug,
            "actuator": "fan1",
            "value": True,
        }
    )

    await worker._handle_manual_command(mock_mqtt_client, app_session_factory, raw)

    mock_mqtt_client.publish.assert_called()
    result = await admin_session.execute(
        select(Command).where(Command.device_id == uuid.UUID(device_id))
    )
    command = result.scalar_one()
    assert command.rule_id is None
    assert command.actuator == "fan1"


async def test_manual_command_loop_drops_malformed_payload(
    app_session_factory: async_sessionmaker[AsyncSession],
    mock_mqtt_client: AsyncMock,
) -> None:
    await worker._handle_manual_command(mock_mqtt_client, app_session_factory, "not json")
    await worker._handle_manual_command(mock_mqtt_client, app_session_factory, json.dumps({}))

    mock_mqtt_client.publish.assert_not_called()


async def test_notification_action_creates_notification_row(
    client: httpx.AsyncClient,
    app_session_factory: async_sessionmaker[AsyncSession],
    admin_session: AsyncSession,
    mock_mqtt_client: AsyncMock,
) -> None:
    owner = await _register(client, "owner4@example.com", "Acme4")
    tenant_id = owner["memberships"][0]["tenant_id"]
    headers = _auth_headers(owner, tenant_id)
    device = await _create_device(client, headers)
    device_id = device["device"]["id"]
    device_slug = device["device"]["slug"]
    await _create_rule(
        client, headers, device_id, action={"type": "notification", "message": "temp too high"}
    )
    await rules_service.load_rule_cache(app_session_factory)
    tenant_slug = await _tenant_slug(admin_session, tenant_id)

    await rules_service.evaluate_and_dispatch(
        mock_mqtt_client,
        app_session_factory,
        uuid.UUID(tenant_id),
        uuid.UUID(device_id),
        tenant_slug,
        device_slug,
        "temperature",
        35.0,
        datetime.now(UTC),
    )

    mock_mqtt_client.publish.assert_not_called()
    result = await admin_session.execute(
        select(Command).where(Command.device_id == uuid.UUID(device_id))
    )
    assert result.scalar_one_or_none() is None

    # notification-type actions use their configured message verbatim,
    # unlike the auto-generated message every other action type gets.
    notification_result = await admin_session.execute(
        select(Notification).where(Notification.device_id == uuid.UUID(device_id))
    )
    notification = notification_result.scalar_one()
    assert notification.message == "temp too high"

    execution_result = await admin_session.execute(
        select(RuleExecution).where(RuleExecution.device_id == uuid.UUID(device_id))
    )
    execution = execution_result.scalar_one()
    action_result = await admin_session.execute(
        select(ActionExecution).where(ActionExecution.rule_execution_id == execution.id)
    )
    notif_action = action_result.scalar_one()
    assert notif_action.action_type == "notification"
    assert notif_action.status == "success"
    # The rule's only configured action is this notification — its index
    # (0) must be captured, not left null (null is only for the *synthetic*
    # auto-generated case with no configured notification action).
    assert notif_action.action_index == 0


async def test_disabled_rule_excluded_from_cache(
    client: httpx.AsyncClient,
    app_session_factory: async_sessionmaker[AsyncSession],
    admin_session: AsyncSession,
    mock_mqtt_client: AsyncMock,
) -> None:
    owner = await _register(client, "owner5@example.com", "Acme5")
    tenant_id = owner["memberships"][0]["tenant_id"]
    headers = _auth_headers(owner, tenant_id)
    device = await _create_device(client, headers)
    device_id = device["device"]["id"]
    device_slug = device["device"]["slug"]
    created = await _create_rule(client, headers, device_id)

    await client.patch(f"/rules/{created['id']}", json={"enabled": False}, headers=headers)
    await rules_service.load_rule_cache(app_session_factory)
    tenant_slug = await _tenant_slug(admin_session, tenant_id)

    await rules_service.evaluate_and_dispatch(
        mock_mqtt_client,
        app_session_factory,
        uuid.UUID(tenant_id),
        uuid.UUID(device_id),
        tenant_slug,
        device_slug,
        "temperature",
        35.0,
        datetime.now(UTC),
    )

    mock_mqtt_client.publish.assert_not_called()


async def test_cross_device_actuator_command_targets_other_device(
    client: httpx.AsyncClient,
    app_session_factory: async_sessionmaker[AsyncSession],
    admin_session: AsyncSession,
    mock_mqtt_client: AsyncMock,
) -> None:
    """A rule triggered by device A's metric commands device B's actuator —
    the dispatcher resolves B's topic slugs via lookup_rule_dispatch_targets.
    """
    owner = await _register(client, "ownerXdev@example.com", "AcmeXdev")
    tenant_id = owner["memberships"][0]["tenant_id"]
    headers = _auth_headers(owner, tenant_id)

    device_a = await _create_device(client, headers)
    catalog_entry_id = (await client.get("/catalog", headers=headers)).json()[0]["id"]
    resp_b = await client.post(
        "/devices",
        json={"name": "Actuator Box", "catalog_entry_id": catalog_entry_id},
        headers=headers,
    )
    device_b = resp_b.json()
    a_id = device_a["device"]["id"]
    a_slug = device_a["device"]["slug"]
    b_id = device_b["device"]["id"]
    b_slug = device_b["device"]["slug"]

    rule_body = {
        "name": "A hot -> B fan",
        "condition": {
            "kind": "leaf",
            "device_id": a_id,
            "metric": "temperature",
            "operator": ">",
            "rhs": {"source": "static", "value": 30.0},
        },
        "actions": [
            {"type": "actuator_command", "device_id": b_id, "actuator": "fan1", "value": True}
        ],
    }
    assert (await client.post("/rules", json=rule_body, headers=headers)).status_code == 201

    await rules_service.load_rule_cache(app_session_factory)
    tenant_slug = await _tenant_slug(admin_session, tenant_id)

    await rules_service.evaluate_and_dispatch(
        mock_mqtt_client,
        app_session_factory,
        uuid.UUID(tenant_id),
        uuid.UUID(a_id),
        tenant_slug,
        a_slug,
        "temperature",
        35.0,
        datetime.now(UTC),
    )

    assert mock_mqtt_client.publish.call_count == 2
    cmd_call = mock_mqtt_client.publish.call_args_list[0]
    assert cmd_call.args[0] == f"{tenant_slug}/{b_slug}/cmd/fan1"

    result = await admin_session.execute(
        select(Command).where(Command.device_id == uuid.UUID(b_id))
    )
    command = result.scalar_one()
    assert command.actuator == "fan1"

    execution_result = await admin_session.execute(
        select(RuleExecution).where(RuleExecution.device_id == uuid.UUID(a_id))
    )
    execution = execution_result.scalar_one()
    action_result = await admin_session.execute(
        select(ActionExecution).where(
            ActionExecution.rule_execution_id == execution.id,
            ActionExecution.action_type == "actuator_command",
        )
    )
    actuator_action = action_result.scalar_one()
    # command_id links to the Command row created for the *target* device
    # (B), not the triggering device (A).
    assert actuator_action.command_id == command.id
    assert actuator_action.detail is not None
    assert actuator_action.detail["device_id"] == b_id


async def test_actuator_command_to_disabled_target_records_failed_action_no_dangling_command(
    client: httpx.AsyncClient,
    app_session_factory: async_sessionmaker[AsyncSession],
    admin_session: AsyncSession,
    mock_mqtt_client: AsyncMock,
) -> None:
    """A target device disabled after the rule was created makes
    _resolve_target return None (an "unusable target") — the action must
    record status="failed" with command_id left NULL, never a dangling id
    with no matching Command row (action_executions.command_id has a real
    FK to commands.id).
    """
    owner = await _register(client, "ownerDisabledTarget@example.com", "AcmeDisabledTarget")
    tenant_id = owner["memberships"][0]["tenant_id"]
    headers = _auth_headers(owner, tenant_id)

    device_a = await _create_device(client, headers)
    catalog_entry_id = (await client.get("/catalog", headers=headers)).json()[0]["id"]
    resp_b = await client.post(
        "/devices",
        json={"name": "Actuator Box", "catalog_entry_id": catalog_entry_id},
        headers=headers,
    )
    device_b = resp_b.json()
    a_id = device_a["device"]["id"]
    a_slug = device_a["device"]["slug"]
    b_id = device_b["device"]["id"]

    rule_body = {
        "name": "A hot -> B fan",
        "condition": {
            "kind": "leaf",
            "device_id": a_id,
            "metric": "temperature",
            "operator": ">",
            "rhs": {"source": "static", "value": 30.0},
        },
        "actions": [
            {"type": "actuator_command", "device_id": b_id, "actuator": "fan1", "value": True}
        ],
    }
    assert (await client.post("/rules", json=rule_body, headers=headers)).status_code == 201
    assert (
        await client.patch(f"/devices/{b_id}", json={"status": "disabled"}, headers=headers)
    ).status_code == 200

    await rules_service.load_rule_cache(app_session_factory)
    tenant_slug = await _tenant_slug(admin_session, tenant_id)

    await rules_service.evaluate_and_dispatch(
        mock_mqtt_client,
        app_session_factory,
        uuid.UUID(tenant_id),
        uuid.UUID(a_id),
        tenant_slug,
        a_slug,
        "temperature",
        35.0,
        datetime.now(UTC),
    )

    mock_mqtt_client.publish.assert_not_called()
    command_result = await admin_session.execute(
        select(Command).where(Command.device_id == uuid.UUID(b_id))
    )
    assert command_result.scalar_one_or_none() is None

    execution_result = await admin_session.execute(
        select(RuleExecution).where(RuleExecution.device_id == uuid.UUID(a_id))
    )
    execution = execution_result.scalar_one()
    action_result = await admin_session.execute(
        select(ActionExecution).where(
            ActionExecution.rule_execution_id == execution.id,
            ActionExecution.action_type == "actuator_command",
        )
    )
    actuator_action = action_result.scalar_one()
    assert actuator_action.status == "failed"
    assert actuator_action.command_id is None


async def test_webhook_exhausts_retries_records_failed_action(
    client: httpx.AsyncClient,
    app_session_factory: async_sessionmaker[AsyncSession],
    admin_session: AsyncSession,
    mock_mqtt_client: AsyncMock,
    monkeypatch: pytest.MonkeyPatch,
    deferred_actions: Any,
) -> None:
    owner = await _register(client, "ownerWebhookFail@example.com", "AcmeWebhookFail")
    tenant_id = owner["memberships"][0]["tenant_id"]
    headers = _auth_headers(owner, tenant_id)
    device = await _create_device(client, headers)
    device_id = device["device"]["id"]
    device_slug = device["device"]["slug"]
    await _create_rule(
        client,
        headers,
        device_id,
        action={"type": "webhook", "url": "https://example.com/hook", "body": {}},
    )
    await rules_service.load_rule_cache(app_session_factory)
    tenant_slug = await _tenant_slug(admin_session, tenant_id)

    mock_post = AsyncMock(side_effect=httpx.ConnectError("boom"))
    monkeypatch.setattr(httpx.AsyncClient, "post", mock_post)

    await rules_service.evaluate_and_dispatch(
        mock_mqtt_client,
        app_session_factory,
        uuid.UUID(tenant_id),
        uuid.UUID(device_id),
        tenant_slug,
        device_slug,
        "temperature",
        35.0,
        datetime.now(UTC),
    )
    # The platform notification row is written inline, before the deferred drain.
    notification_result = await admin_session.execute(
        select(Notification).where(Notification.device_id == uuid.UUID(device_id))
    )
    assert notification_result.scalar_one_or_none() is not None

    await deferred_actions.drain()

    assert mock_post.await_count == 4  # initial + 3 retries
    execution_result = await admin_session.execute(
        select(RuleExecution).where(RuleExecution.device_id == uuid.UUID(device_id))
    )
    execution = execution_result.scalar_one()
    action_result = await admin_session.execute(
        select(ActionExecution).where(
            ActionExecution.rule_execution_id == execution.id,
            ActionExecution.action_type == "webhook",
        )
    )
    webhook_action = action_result.scalar_one()
    assert webhook_action.status == "failed"
    assert webhook_action.detail is not None
    assert webhook_action.detail["attempts"] == 4
    assert "boom" in webhook_action.detail["error"]

    # And it surfaces in the tenant-wide failed-actions feed.
    failed = await client.get("/rules/failed-actions", headers=headers)
    assert failed.status_code == 200
    assert any(a["action_type"] == "webhook" for a in failed.json())


async def test_execution_history_write_failure_never_breaks_dispatch(
    client: httpx.AsyncClient,
    app_session_factory: async_sessionmaker[AsyncSession],
    admin_session: AsyncSession,
    mock_mqtt_client: AsyncMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Forces the combined rule_executions/action_executions write to raise —
    evaluate_and_dispatch must still complete without raising, the Command/
    Notification rows must still exist, and no RuleExecution row should
    exist. Proves the history-write's own defensive try/except end to end,
    not just by code inspection.
    """
    owner = await _register(client, "ownerHistoryFail@example.com", "AcmeHistoryFail")
    tenant_id = owner["memberships"][0]["tenant_id"]
    headers = _auth_headers(owner, tenant_id)
    device = await _create_device(client, headers)
    device_id = device["device"]["id"]
    device_slug = device["device"]["slug"]
    await _create_rule(client, headers, device_id)
    await rules_service.load_rule_cache(app_session_factory)
    tenant_slug = await _tenant_slug(admin_session, tenant_id)

    monkeypatch.setattr(
        rules_service, "_record_rule_execution", AsyncMock(side_effect=Exception("boom"))
    )

    await rules_service.evaluate_and_dispatch(
        mock_mqtt_client,
        app_session_factory,
        uuid.UUID(tenant_id),
        uuid.UUID(device_id),
        tenant_slug,
        device_slug,
        "temperature",
        35.0,
        datetime.now(UTC),
    )

    command_result = await admin_session.execute(
        select(Command).where(Command.device_id == uuid.UUID(device_id))
    )
    assert command_result.scalar_one_or_none() is not None
    notification_result = await admin_session.execute(
        select(Notification).where(Notification.device_id == uuid.UUID(device_id))
    )
    assert notification_result.scalar_one_or_none() is not None
    execution_result = await admin_session.execute(
        select(RuleExecution).where(RuleExecution.device_id == uuid.UUID(device_id))
    )
    assert execution_result.scalar_one_or_none() is None


async def test_unknown_action_type_records_failed_unknown_action(
    client: httpx.AsyncClient,
    app_session_factory: async_sessionmaker[AsyncSession],
    admin_session: AsyncSession,
    mock_mqtt_client: AsyncMock,
) -> None:
    """`ActionRequest`'s discriminated union rejects any type outside
    actuator_command/webhook/notification at the API boundary, so this path
    is only reachable via data that bypasses request validation — construct
    it directly via the ORM (admin_session, bypasses RLS) rather than the API.
    """
    owner = await _register(client, "ownerUnknownAction@example.com", "AcmeUnknownAction")
    tenant_id = uuid.UUID(owner["memberships"][0]["tenant_id"])
    headers = _auth_headers(owner, str(tenant_id))
    device = await _create_device(client, headers)
    device_id = uuid.UUID(device["device"]["id"])
    device_slug = device["device"]["slug"]

    rule_id = uuid.uuid4()
    async with admin_session.begin():
        admin_session.add(
            Rule(
                id=rule_id,
                tenant_id=tenant_id,
                name="Unknown action rule",
                type="threshold",
                trigger={"type": "metric"},
                condition={
                    "kind": "leaf",
                    "device_id": str(device_id),
                    "metric": "temperature",
                    "operator": ">",
                    "rhs": {"source": "static", "value": 30.0},
                },
                execution_policy={"strategy": "edge", "for_duration": 0, "cooldown": 0},
                actions=[{"type": "carrier_pigeon"}],
                enabled=True,
            )
        )

    tenant_slug = await _tenant_slug(admin_session, str(tenant_id))
    await rules_service.load_rule_cache(app_session_factory)

    await rules_service.evaluate_and_dispatch(
        mock_mqtt_client,
        app_session_factory,
        tenant_id,
        device_id,
        tenant_slug,
        device_slug,
        "temperature",
        35.0,
        datetime.now(UTC),
    )

    execution_result = await admin_session.execute(
        select(RuleExecution).where(RuleExecution.rule_id == rule_id)
    )
    execution = execution_result.scalar_one()
    action_result = await admin_session.execute(
        select(ActionExecution).where(
            ActionExecution.rule_execution_id == execution.id,
            ActionExecution.action_type == "unknown",
        )
    )
    unknown_action = action_result.scalar_one()
    assert unknown_action.status == "failed"
    assert unknown_action.detail is not None
    assert unknown_action.detail["action_type"] == "carrier_pigeon"
