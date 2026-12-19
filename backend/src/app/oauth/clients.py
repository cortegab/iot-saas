"""The OAuth clients that may link to a user's workspace (account linking).

Configuration, not a table: there are a handful, each set up by hand on the
other side (Amazon's console, later Google's). A client is off while its
secret is empty. Redirect URIs are matched exactly, never by prefix.
"""

import hmac
from dataclasses import dataclass

from app.config import settings

DEVICES_CONTROL = "devices:control"
ASSISTANT_USE = "assistant:use"
KNOWN_SCOPES = frozenset({DEVICES_CONTROL, ASSISTANT_USE})


@dataclass(frozen=True)
class OAuthClient:
    client_id: str
    name: str
    redirect_uris: frozenset[str]
    scopes: frozenset[str]
    secret: str

    @property
    def enabled(self) -> bool:
        return bool(self.secret)

    def secret_matches(self, presented: str) -> bool:
        return self.enabled and hmac.compare_digest(presented.encode(), self.secret.encode())


# Amazon's vendor id for this account; the three regions' redirect URLs are
# what the Alexa console's Account Linking page lists.
_ALEXA_VENDOR_ID = "MYNWLISIRJUWZ"


def _alexa() -> OAuthClient:
    return OAuthClient(
        client_id="alexa",
        name="Amazon Alexa",
        redirect_uris=frozenset(
            f"https://{host}/api/skill/link/{_ALEXA_VENDOR_ID}"
            for host in ("pitangui.amazon.com", "layla.amazon.com", "alexa.amazon.co.jp")
        ),
        # Both models of the multi-capability skill share one account link, so
        # the link asks for both from the start (docs/plans/alexa-voice-ai.md).
        scopes=frozenset({DEVICES_CONTROL, ASSISTANT_USE}),
        secret=settings.alexa_oauth_client_secret.get_secret_value(),
    )


def get_client(client_id: str) -> OAuthClient | None:
    """The enabled client with this id, or None. Read per call so a test (or a
    settings reload) changing the secret takes effect."""
    clients = {c.client_id: c for c in (_alexa(),)}
    client = clients.get(client_id)
    return client if client is not None and client.enabled else None


def client_ids() -> list[str]:
    return ["alexa"]
