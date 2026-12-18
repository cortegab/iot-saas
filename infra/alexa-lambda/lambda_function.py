"""iodriven-alexa: the Alexa Smart Home skill's Lambda (us-east-1).

A thin proxy (docs/plans/alexa-voice-ai.md): it takes the account-linking
token out of each directive and forwards the directive to the IO Driven API,
which does everything else. Standard library only, so it can be pasted into
the Lambda console's code editor as is.

Environment variable: IODRIVEN_API_URL (default https://api.iodriven.tech).
Set the function's timeout to 8 seconds (Alexa's own limit).
"""

import json
import os
import urllib.error
import urllib.request
import uuid

API_URL = os.environ.get("IODRIVEN_API_URL", "https://api.iodriven.tech").rstrip("/")
TIMEOUT_SECONDS = 7.5


def _token(directive):
    payload = directive.get("payload") or {}
    endpoint = directive.get("endpoint") or {}
    for scope in (endpoint.get("scope"), payload.get("scope"), payload.get("grantee")):
        if isinstance(scope, dict) and scope.get("token"):
            return scope["token"]
    return None


def _error(directive, error_type, message):
    header = directive.get("header") or {}
    event = {
        "header": {
            "namespace": "Alexa",
            "name": "ErrorResponse",
            "payloadVersion": "3",
            "messageId": str(uuid.uuid4()),
        },
        "payload": {"type": error_type, "message": message},
    }
    if header.get("correlationToken"):
        event["header"]["correlationToken"] = header["correlationToken"]
    if directive.get("endpoint"):
        event["endpoint"] = {"endpointId": directive["endpoint"].get("endpointId", "")}
    return {"event": event}


def lambda_handler(event, context):
    directive = (event or {}).get("directive") or {}
    header = directive.get("header") or {}
    print("directive", header.get("namespace"), header.get("name"))
    token = _token(directive)
    if not token:
        return _error(directive, "INVALID_AUTHORIZATION_CREDENTIAL", "No account link.")
    request = urllib.request.Request(
        f"{API_URL}/alexa/directive",
        data=json.dumps({"directive": directive}).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        print("api status", exc.code)
        if exc.code == 401:
            return _error(directive, "INVALID_AUTHORIZATION_CREDENTIAL", "Link IO Driven again.")
        if exc.code == 403:
            return _error(directive, "INVALID_AUTHORIZATION_CREDENTIAL", "Needs an owner or admin.")
        return _error(directive, "INTERNAL_ERROR", "IO Driven had a problem.")
    except Exception as exc:  # timeouts, DNS, bad JSON
        print("api unreachable", type(exc).__name__)
        return _error(directive, "BRIDGE_UNREACHABLE", "IO Driven is unreachable.")
