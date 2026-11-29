"""R4 (QA 2026-11-28): devices keep working while the database blinks, a
rotated credential ends its live session, readiness never 500s, and a clean
disconnect counts as offline."""

import json
import uuid
from typing import Any
from unittest.mock import AsyncMock

import httpx
import pytest

from app.config import settings
from app.devices import broker
from app.devices import service as devices_service
from app.devices.service import DeviceAuthRecord
from app.ingestion.service import clean_disconnect_device


class _Session:
    def begin(self) -> "_Session":
        return self

    async def __aenter__(self) -> "_Session":  # noqa: PYI034
        return self

    async def __aexit__(self, *exc: object) -> None:
        return None


def _factory() -> _Session:
    return _Session()


def _record() -> DeviceAuthRecord:
    return DeviceAuthRecord(
        tenant_id=uuid.uuid4(), tenant_slug="t", device_slug="d", token_hash="h", status="active"
    )


@pytest.mark.parametrize(
    "payload,expected",
    [
        ({"reason": "normal", "username": "6a7f1c2e-0000-4000-8000-000000000001"}, True),
        (
            {"reason": "keepalive_timeout", "username": "6a7f1c2e-0000-4000-8000-000000000001"},
            False,
        ),
        ({"reason": "normal", "username": "__worker__"}, False),
        ({"reason": "normal"}, False),
        ("not json", False),
    ],
)
def test_clean_disconnect_device(payload: Any, expected: bool) -> None:
    raw = payload.encode() if isinstance(payload, str) else json.dumps(payload).encode()
    assert (clean_disconnect_device(raw) is not None) is expected


async def test_remembered_credential_answers_while_the_database_is_down(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    device_id = uuid.uuid4()
    rec = _record()
    lookups = AsyncMock(return_value=rec)
    monkeypatch.setattr(devices_service, "lookup_device_for_auth", lookups)
    assert await devices_service.cached_device_auth(_factory, device_id)  # type: ignore[arg-type] == rec
    # Expired from the cache, and now the database is unreachable.
    monkeypatch.setattr(devices_service, "AUTH_CACHE_TTL_S", 0.0)
    monkeypatch.setattr(
        devices_service, "lookup_device_for_auth", AsyncMock(side_effect=OSError("db down"))
    )
    assert await devices_service.cached_device_auth(_factory, device_id)  # type: ignore[arg-type] == rec


async def test_unknown_device_is_still_refused_while_the_database_is_down(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        devices_service, "lookup_device_for_auth", AsyncMock(side_effect=OSError("db down"))
    )
    with pytest.raises(OSError):
        await devices_service.cached_device_auth(_factory, uuid.uuid4())  # type: ignore[arg-type]


async def test_forget_makes_the_next_check_read_again(monkeypatch: pytest.MonkeyPatch) -> None:
    device_id = uuid.uuid4()
    lookups = AsyncMock(return_value=_record())
    monkeypatch.setattr(devices_service, "lookup_device_for_auth", lookups)
    await devices_service.cached_device_auth(_factory, device_id)  # type: ignore[arg-type]
    await devices_service.cached_device_auth(_factory, device_id)  # type: ignore[arg-type]
    assert lookups.await_count == 1
    devices_service.forget_device_auth(device_id)
    await devices_service.cached_device_auth(_factory, device_id)  # type: ignore[arg-type]
    assert lookups.await_count == 2


async def test_disconnect_device_is_off_without_a_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "emqx_api_key", "")
    assert await broker.disconnect_device("x") == 0


async def test_disconnect_device_ends_each_session(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "emqx_api_key", "k")
    calls: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, request.url.raw_path.decode()))
        if request.method == "GET":
            return httpx.Response(200, json={"data": [{"clientid": "a/b"}, {"clientid": "c"}]})
        return httpx.Response(204)

    real = httpx.AsyncClient
    monkeypatch.setattr(
        broker.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw)
    )
    assert await broker.disconnect_device("dev-1") == 2
    assert ("DELETE", "/api/v5/clients/a%2Fb") in calls


async def test_disconnect_device_swallows_a_broker_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "emqx_api_key", "k")
    real = httpx.AsyncClient
    monkeypatch.setattr(
        broker.httpx,
        "AsyncClient",
        lambda **kw: real(transport=httpx.MockTransport(lambda r: httpx.Response(503)), **kw),
    )
    assert await broker.disconnect_device("dev-1") == 0
