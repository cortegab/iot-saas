"""R2 (QA 2026-11-28): commands you can trust. A device that acks before the
command's row is written still gets its ack recorded; the API answers a
manual command with the id it's published under; the command list carries
who sent it and when it expired."""

import asyncio
import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock

import httpx
import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import worker
from app.commands import service as commands_service
from app.commands.models import Command
from app.ingestion.service import ParsedAckTopic
from app.tenants.models import Tenant


async def _owner_with_device(
    client: httpx.AsyncClient, email: str
) -> tuple[dict[str, str], dict[str, Any]]:
    body = (
        await client.post(
            "/auth/register",
            json={"email": email, "password": "Passw0rd!", "tenant_name": email.split("@")[0]},
        )
    ).json()
    headers = {
        "Authorization": f"Bearer {body['access_token']}",
        "X-Tenant-Id": body["memberships"][0]["tenant_id"],
    }
    entry = await client.post(
        "/catalog",
        json={"name": "Fan box", "actuators": [{"name": "Fan", "key": "fan1"}]},
        headers=headers,
    )
    dev = await client.post(
        "/devices", json={"name": "Bay", "catalog_entry_id": entry.json()["id"]}, headers=headers
    )
    return headers, dev.json()


@pytest.fixture
def mqtt() -> AsyncMock:
    return AsyncMock()


async def test_record_ack_reports_an_unknown_command(
    app_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    assert (
        await commands_service.record_ack(
            app_session_factory, uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
        )
        is False
    )


async def test_an_ack_that_beats_the_insert_is_still_recorded(
    client: httpx.AsyncClient,
    app_session_factory: async_sessionmaker[AsyncSession],
    admin_session: AsyncSession,
    mqtt: AsyncMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers, dev = await _owner_with_device(client, "ackrace@example.com")
    tenant_id = uuid.UUID(headers["X-Tenant-Id"])
    device_id = uuid.UUID(dev["device"]["id"])
    tenant_slug = (
        await admin_session.execute(select(Tenant.slug).where(Tenant.id == tenant_id))
    ).scalar_one()
    monkeypatch.setattr(worker, "ACK_RETRY_DELAYS_S", (0.05, 0.1, 0.2, 0.4))
    command_id = uuid.uuid4()

    # The ack arrives first ...
    await worker._handle_ack(
        app_session_factory,
        ParsedAckTopic(tenant_slug=tenant_slug, device_slug=dev["device"]["slug"], actuator="fan1"),
        json.dumps({"command_id": str(command_id)}).encode(),
    )
    # ... then the command row is written.
    await commands_service.dispatch_command(
        mqtt,
        app_session_factory,
        tenant_id,
        device_id,
        None,
        datetime.now(UTC),
        tenant_slug,
        dev["device"]["slug"],
        actuator="fan1",
        value=True,
        command_id=command_id,
    )
    await asyncio.gather(*list(worker._ack_retries))

    command = (
        await admin_session.execute(select(Command).where(Command.id == command_id))
    ).scalar_one()
    assert command.acked_at is not None


async def test_manual_command_answers_with_the_id_it_is_published_under(
    client: httpx.AsyncClient,
    app_session_factory: async_sessionmaker[AsyncSession],
    admin_session: AsyncSession,
    mqtt: AsyncMock,
    _mock_redis_publish: AsyncMock,
) -> None:
    headers, dev = await _owner_with_device(client, "manualid@example.com")
    resp = await client.post(
        f"/devices/{dev['device']['id']}/commands",
        json={"actuator": "fan1", "value": True},
        headers=headers,
    )
    assert resp.status_code == 202
    command_id = resp.json()["id"]
    raw = next(
        c.args[1]
        for c in _mock_redis_publish.call_args_list
        if c.args[0] == commands_service.MANUAL_COMMAND_CHANNEL
    )
    assert json.loads(raw)["command_id"] == command_id

    await worker._handle_manual_command(mqtt, app_session_factory, raw)

    listed = (await client.get(f"/devices/{dev['device']['id']}/commands", headers=headers)).json()
    assert listed[0]["id"] == command_id
    me = (await client.get("/auth/me", headers=headers)).json()
    assert listed[0]["requested_by"] == me["id"]
    assert listed[0]["expired_at"] is None


async def test_command_list_carries_expiry(
    client: httpx.AsyncClient,
    app_session_factory: async_sessionmaker[AsyncSession],
    admin_session: AsyncSession,
    mqtt: AsyncMock,
) -> None:
    headers, dev = await _owner_with_device(client, "expiry-list@example.com")
    tenant_id = uuid.UUID(headers["X-Tenant-Id"])
    tenant_slug = (
        await admin_session.execute(select(Tenant.slug).where(Tenant.id == tenant_id))
    ).scalar_one()
    cid = await commands_service.dispatch_command(
        mqtt,
        app_session_factory,
        tenant_id,
        uuid.UUID(dev["device"]["id"]),
        None,
        datetime.now(UTC),
        tenant_slug,
        dev["device"]["slug"],
        actuator="fan1",
        value=True,
    )
    expired = datetime.now(UTC) - timedelta(seconds=1)
    await admin_session.execute(update(Command).where(Command.id == cid).values(expired_at=expired))
    await admin_session.commit()
    listed = (await client.get(f"/devices/{dev['device']['id']}/commands", headers=headers)).json()
    assert listed[0]["expired_at"] is not None
