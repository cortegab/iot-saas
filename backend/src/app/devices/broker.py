"""The broker side of a device's credential (QA 2026-11-28, R4).

Rotating a credential or disabling/deleting a device refuses *new*
connections at once (EMQX asks the API on every connect and publish), but a
session that is already connected stays up until it drops. disconnect_device
ends it through EMQX's REST API, so a leaked credential stops working the
moment it's rotated. Best-effort: off when no API key is configured, and an
unreachable broker is logged, never raised (the change is already saved).
"""

import logging
from urllib.parse import quote

import httpx

from app.config import settings

log = logging.getLogger(__name__)


async def disconnect_device(username: str) -> int:
    """Disconnect every live session that logged in as `username` (a device's
    id). Returns how many were ended."""
    if not settings.emqx_api_key:
        return 0
    auth = (settings.emqx_api_key, settings.emqx_api_secret.get_secret_value())
    try:
        async with httpx.AsyncClient(
            base_url=settings.emqx_api_url, auth=auth, timeout=5
        ) as client:
            resp = await client.get("/clients", params={"username": username, "limit": 100})
            resp.raise_for_status()
            client_ids = [str(c["clientid"]) for c in resp.json().get("data", [])]
            for client_id in client_ids:
                await client.delete(f"/clients/{quote(client_id, safe='')}")
    except (httpx.HTTPError, ValueError, KeyError):
        log.warning("couldn't disconnect device %s at the broker", username, exc_info=True)
        return 0
    if client_ids:
        log.info("disconnected %d session(s) of device %s", len(client_ids), username)
    return len(client_ids)
