"""R2: a firing saves rule state shortly, so a restart right after it can't
fire the rule again."""

import asyncio
from unittest.mock import AsyncMock

import pytest

from app.rules import service


async def test_firings_close_together_share_one_checkpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    snap = AsyncMock()
    monkeypatch.setattr(service, "snapshot_rule_states", snap)
    monkeypatch.setattr(service, "CHECKPOINT_AFTER_FIRING_S", 0.01)
    service.request_state_checkpoint()
    service.request_state_checkpoint()
    assert service._checkpoint_task is not None
    await service._checkpoint_task
    assert snap.await_count == 1
    service.request_state_checkpoint()
    await service._checkpoint_task
    assert snap.await_count == 2
    await asyncio.sleep(0)
