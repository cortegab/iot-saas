"""The Alexa Lambda proxy (infra/alexa-lambda): which token it forwards, and
what Alexa hears when the API refuses or can't be reached."""

import importlib.util
import io
import json
import urllib.error
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

PATH = Path(__file__).resolve().parents[3] / "infra" / "alexa-lambda" / "lambda_function.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("alexa_lambda", PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _event(**directive: Any) -> dict[str, Any]:
    return {"directive": {"header": {"namespace": "Alexa", "name": "ReportState"}, **directive}}


def test_token_from_endpoint_payload_or_grantee() -> None:
    lam = _load()
    assert lam._token({"endpoint": {"scope": {"token": "a"}}}) == "a"
    assert lam._token({"payload": {"scope": {"token": "b"}}}) == "b"
    assert lam._token({"payload": {"grantee": {"token": "c"}}}) == "c"
    assert lam._token({}) is None


def test_forwards_with_bearer(monkeypatch: pytest.MonkeyPatch) -> None:
    lam = _load()
    seen: dict[str, Any] = {}

    def fake_urlopen(request: Any, timeout: float) -> Any:
        seen["auth"] = request.headers["Authorization"]
        seen["url"] = request.full_url
        return io.BytesIO(json.dumps({"event": {"ok": True}}).encode())

    monkeypatch.setattr(lam.urllib.request, "urlopen", fake_urlopen)
    out = lam.lambda_handler(_event(endpoint={"endpointId": "x", "scope": {"token": "t"}}), None)
    assert out == {"event": {"ok": True}}
    assert seen["auth"] == "Bearer t"
    assert seen["url"].endswith("/alexa/directive")


def test_errors_become_alexa_error_responses(monkeypatch: pytest.MonkeyPatch) -> None:
    lam = _load()
    event = _event(endpoint={"endpointId": "x", "scope": {"token": "t"}})

    def unauthorized(request: Any, timeout: float) -> Any:
        raise urllib.error.HTTPError(request.full_url, 401, "no", {}, None)  # type: ignore[arg-type]

    monkeypatch.setattr(lam.urllib.request, "urlopen", unauthorized)
    out = lam.lambda_handler(event, None)
    assert out["event"]["payload"]["type"] == "INVALID_AUTHORIZATION_CREDENTIAL"

    def down(request: Any, timeout: float) -> Any:
        raise TimeoutError

    monkeypatch.setattr(lam.urllib.request, "urlopen", down)
    assert lam.lambda_handler(event, None)["event"]["payload"]["type"] == "BRIDGE_UNREACHABLE"
    assert lam.lambda_handler(_event(), None)["event"]["payload"]["type"] == (
        "INVALID_AUTHORIZATION_CREDENTIAL"
    )


def test_custom_requests_route_to_the_assistant(monkeypatch: pytest.MonkeyPatch) -> None:
    lam = _load()
    event = {
        "request": {"type": "IntentRequest", "locale": "es-MX"},
        "context": {"System": {"user": {"accessToken": "tok"}}},
    }
    seen: dict[str, Any] = {}

    def fake_urlopen(request: Any, timeout: float) -> Any:
        seen["url"] = request.full_url
        seen["auth"] = request.headers["Authorization"]
        return io.BytesIO(json.dumps({"version": "1.0", "response": {}}).encode())

    monkeypatch.setattr(lam.urllib.request, "urlopen", fake_urlopen)
    assert lam.lambda_handler(event, None) == {"version": "1.0", "response": {}}
    assert seen["url"].endswith("/alexa/assistant")
    assert seen["auth"] == "Bearer tok"

    # Not linked: a spoken prompt (in the request's language) and a LinkAccount card.
    unlinked = lam.lambda_handler({"request": {"type": "LaunchRequest", "locale": "es-US"}}, None)
    assert unlinked["response"]["card"] == {"type": "LinkAccount"}
    assert unlinked["response"]["outputSpeech"]["text"].startswith("Para usar IO Driven")
