"""iodriven-alexa: the IO Driven skill's Lambda (us-east-1), for both of the
multi-capability skill's models.

A thin proxy (docs/plans/alexa-voice-ai.md): it takes the account-linking
token out of each request and forwards it to the IO Driven API, which does
everything else.
- Smart Home directives ({"directive": ...}) → POST /alexa/directive
- Custom-model requests ({"request": ...}, "Alexa, ask IO Driven …")
  → POST /alexa/assistant
Standard library only, so it can be pasted into the Lambda console's code
editor as is.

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


_SPEECH = {
    "en": {
        "link": "To use IO Driven, link your account in the Alexa app. I sent a card there.",
        "role": "Only owners and admins of the workspace can use the IO Driven assistant.",
        "slow": "IO Driven is taking too long to answer. Please try again.",
        "error": "IO Driven had a problem. Please try again later.",
    },
    "es": {
        "link": "Para usar IO Driven, vincula tu cuenta en la app de Alexa. Te envié una tarjeta.",
        "role": "Solo los propietarios y administradores del espacio pueden usar el asistente.",
        "slow": "IO Driven está tardando demasiado en responder. Inténtalo de nuevo.",
        "error": "IO Driven tuvo un problema. Inténtalo más tarde.",
    },
}


def _speak(event, key, link_card=False):
    locale = str(((event or {}).get("request") or {}).get("locale") or "en-US")
    text = _SPEECH["es" if locale.lower().startswith("es") else "en"][key]
    response = {"outputSpeech": {"type": "PlainText", "text": text}, "shouldEndSession": True}
    if link_card:
        response["card"] = {"type": "LinkAccount"}
    return {"version": "1.0", "response": response}


def _custom_token(event):
    system = ((event.get("context") or {}).get("System") or {}).get("user") or {}
    session = (event.get("session") or {}).get("user") or {}
    return system.get("accessToken") or session.get("accessToken")


def _custom(event):
    request_type = (event.get("request") or {}).get("type")
    print("custom", request_type)
    token = _custom_token(event)
    if not token:
        return _speak(event, "link", link_card=True)
    request = urllib.request.Request(
        f"{API_URL}/alexa/assistant",
        data=json.dumps(event).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        print("api status", exc.code)
        if exc.code == 401:
            return _speak(event, "link", link_card=True)
        if exc.code == 403:
            return _speak(event, "role")
        return _speak(event, "error")
    except TimeoutError:
        return _speak(event, "slow")
    except Exception as exc:  # DNS, connection, bad JSON
        print("api unreachable", type(exc).__name__)
        return _speak(event, "error")


def lambda_handler(event, context):
    if "directive" not in (event or {}) and "request" in (event or {}):
        return _custom(event)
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
