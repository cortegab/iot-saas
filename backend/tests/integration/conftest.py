"""Shared pytest fixtures for the integration test suite.

Integration tests run against the real `iot_test` Postgres database (see the
one-time bootstrap documented in CLAUDE.md §8) — never a mock or an in-memory
substitute. Row-Level Security has no SQLite equivalent, and the whole point of
this phase's RLS tests is to prove the real Postgres policies, not a stand-in.

Scoped to tests/integration/ specifically (not the shared tests/ root) so
tests/unit/'s pure, no-I/O tests never trigger the DB connections / Redis
monkeypatching below — mixing many rapid-fire pure unit tests with these
autouse DB fixtures was observed to hang the suite (accumulated asyncpg
connections/event-loop state across dozens of back-to-back tests that never
needed a connection in the first place).
"""

import os
from collections.abc import AsyncGenerator, Coroutine
from dataclasses import dataclass, field
from typing import Any
from unittest.mock import AsyncMock

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

# Override both to run a second suite at once against another migrated
# database (e.g. iot_test2): the suites truncate tables between tests, so two
# runs on one database break each other.
ADMIN_TEST_URL = os.environ.get(
    "TEST_ADMIN_DATABASE_URL", "postgresql+asyncpg://iot:iot_dev_password@127.0.0.1:5432/iot_test"
)
APP_TEST_URL = os.environ.get(
    "TEST_APP_DATABASE_URL",
    "postgresql+asyncpg://iot_app:iot_app_dev_password@127.0.0.1:5432/iot_test",
)

# Continuous aggregates (telemetry_1m/telemetry_1h) aren't cleaned between
# tests: they're materialized views, not tables; tests that care about rollup
# contents refresh them explicitly instead.


@pytest_asyncio.fixture
async def admin_engine() -> AsyncGenerator[AsyncEngine, None]:
    """Connects as `iot` (superuser) — bypasses RLS. Used for test setup/teardown
    and the explicit negative-control test proving that bypass is understood and
    scoped to migrations/tooling, never the running app.
    """
    engine = create_async_engine(ADMIN_TEST_URL)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def admin_session(admin_engine: AsyncEngine) -> AsyncGenerator[AsyncSession, None]:
    factory = async_sessionmaker(admin_engine, expire_on_commit=False)
    async with factory() as session:
        yield session


@pytest_asyncio.fixture
async def app_engine() -> AsyncGenerator[AsyncEngine, None]:
    """Connects as `iot_app` — the same non-superuser role the running API/worker
    use, so RLS policies apply exactly as they would to a real request.
    """
    engine = create_async_engine(APP_TEST_URL)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def app_session_factory(
    app_engine: AsyncEngine,
) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(app_engine, expire_on_commit=False)


@pytest_asyncio.fixture
async def client(app_engine: AsyncEngine) -> AsyncGenerator[httpx.AsyncClient, None]:
    """An httpx.AsyncClient wired directly to the real FastAPI app (ASGI transport,
    no live server process), with app.db.get_session overridden to use the
    `iot_app`/iot_test engine instead of the dev database — mirroring get_session's
    real transaction-wrapping behavior exactly, just pointed at the test DB.
    """
    from app.db import get_session, get_session_factory
    from app.main import app

    session_factory = async_sessionmaker(app_engine, expire_on_commit=False)

    async def override_get_session() -> AsyncGenerator[AsyncSession, None]:
        async with session_factory() as session:
            async with session.begin():
                yield session
            for callback in session.info.pop("post_commit_callbacks", []):
                await callback()

    app.dependency_overrides[get_session] = override_get_session
    app.dependency_overrides[get_session_factory] = lambda: session_factory
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def _mock_redis_xadd(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    """app.redis.redis_client is a process-wide singleton bound to whatever
    event loop was running when it was first constructed. pytest-asyncio
    gives each test its own event loop, so any real call on it here raises
    "Task attached to a different loop" — and can poison the shared client
    for every test that runs afterward in the same process, cascading well
    beyond the one test that first touched it. Every test gets a mocked
    xadd/publish instead (autouse — no test needs to opt in); nothing in this
    suite needs telemetry or rule-invalidation messages to actually reach
    Redis.
    """
    mock = AsyncMock(return_value=b"0-1")
    monkeypatch.setattr("app.redis.redis_client.xadd", mock)
    return mock


@pytest.fixture(autouse=True)
def _mock_redis_publish(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    mock = AsyncMock(return_value=0)
    monkeypatch.setattr("app.redis.redis_client.publish", mock)
    return mock


@pytest.fixture(autouse=True)
def redis_kv(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """In-memory stand-in for redis_client.set/get — the rule-state checkpoint
    (Phase 5) is the only KV use. Same process-wide-singleton / event-loop
    reason as the xadd/publish mocks above. A test can read/write the returned
    dict directly to inspect or seed the checkpoint blob."""
    store: dict[str, str] = {}

    async def _set(key: str, value: str, **_kwargs: Any) -> bool:
        store[key] = value
        return True

    async def _get(key: str) -> str | None:
        return store.get(key)

    async def _getdel(key: str) -> str | None:
        return store.pop(key, None)

    monkeypatch.setattr("app.redis.redis_client.set", _set)
    monkeypatch.setattr("app.redis.redis_client.get", _get)
    monkeypatch.setattr("app.redis.redis_client.getdel", _getdel)
    return store


@pytest.fixture(autouse=True)
def redis_sets(monkeypatch: pytest.MonkeyPatch) -> dict[str, set[str]]:
    """In-memory stand-in for redis_client.sadd/srem/smembers — the latched-
    rules set (rules.service.RULES_LATCHED_REDIS_KEY), read on every rule
    response. Same event-loop reason as redis_kv above."""
    sets: dict[str, set[str]] = {}

    async def _sadd(key: str, *members: str) -> int:
        before = len(sets.setdefault(key, set()))
        sets[key].update(members)
        return len(sets[key]) - before

    async def _srem(key: str, *members: str) -> int:
        current = sets.get(key, set())
        removed = len(current & set(members))
        current.difference_update(members)
        return removed

    async def _smembers(key: str) -> set[str]:
        return set(sets.get(key, set()))

    monkeypatch.setattr("app.redis.redis_client.sadd", _sadd)
    monkeypatch.setattr("app.redis.redis_client.srem", _srem)
    monkeypatch.setattr("app.redis.redis_client.smembers", _smembers)
    return sets


@dataclass
class DeferredActions:
    """Collects the webhook/email delivery coroutines app.rules.service would
    spawn as background tasks, so a test can run them synchronously."""

    pending: list[Coroutine[Any, Any, None]] = field(default_factory=list)

    async def drain(self) -> None:
        while self.pending:
            await self.pending.pop(0)


@pytest.fixture
def deferred_actions(monkeypatch: pytest.MonkeyPatch) -> DeferredActions:
    from app.rules import executors
    from app.rules import service as rules_service

    box = DeferredActions()
    monkeypatch.setattr(rules_service, "_spawn_deferred", box.pending.append)
    monkeypatch.setattr(executors, "_sleep", AsyncMock())
    return box


@pytest_asyncio.fixture(autouse=True)
async def clean_tables(admin_session: AsyncSession) -> AsyncGenerator[None, None]:
    """Truncate every app table after each test so tests never leak state into
    one another. Runs as `iot` specifically so the cleanup itself isn't subject
    to RLS.
    """
    yield
    # DELETE, not TRUNCATE: TRUNCATE gives every table and index a new file
    # and fsyncs it, which took 20-40 s per test on a loaded dev machine; a
    # DELETE of a test's few rows takes milliseconds. Every table in public
    # (so a new one is never forgotten), with foreign-key triggers off for
    # this transaction so the order doesn't matter (superuser only).
    tables = (
        await admin_session.execute(
            text(
                "SELECT tablename FROM pg_tables WHERE schemaname = 'public' "
                "AND tablename <> 'alembic_version'"
            )
        )
    ).scalars()
    await admin_session.execute(text("SET LOCAL session_replication_role = replica"))
    for table in tables:
        await admin_session.execute(text(f'DELETE FROM "{table}"'))
    await admin_session.commit()


@pytest.fixture(autouse=True)
def _reset_worker_rule_caches() -> Any:
    """The worker-side module globals in app.rules.service (populated by
    load_rule_cache and mutated by the hot path) are process-wide and NOT
    rebuilt between tests the way the DB is truncated. Clear the mutable ones
    after each test so rule-state / rule-health carry-over can't cross tests.
    """
    yield
    from app.rules import service as rules_service

    rules_service._rule_cache.clear()
    rules_service._rules_by_id.clear()
    rules_service._scheduled_rules.clear()
    rules_service._device_status_rules.clear()
    rules_service._device_online_tracks.clear()
    rules_service._rule_states.clear()
    rules_service._rule_fingerprints.clear()
    rules_service._rule_health_tracks.clear()
    rules_service._signal_value_cache.clear()
    rules_service._staleness_thresholds.clear()
