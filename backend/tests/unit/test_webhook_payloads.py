"""R5 (QA 2026-11-28): webhooks say what happened — placeholders in the body,
X-IODriven-* headers, and an HMAC signature when the workspace has a secret."""

import hashlib
import hmac
import json

from app.rules.executors import render_body, signature_header, webhook_request

EVENT = {
    "rule": "Tank low",
    "rule_id": "r1",
    "device": "tank-1",
    "device_id": "d1",
    "metric": "level",
    "value": 12.5,
    "event": "fired",
    "time": "2026-11-28T10:00:00Z",
    "delivery_id": "x1",
}


def test_whole_placeholder_keeps_the_value_type() -> None:
    assert render_body({"v": "{{value}}", "n": "{{ value }}"}, EVENT) == {"v": 12.5, "n": 12.5}


def test_placeholders_inside_text_are_written_out() -> None:
    body = {"text": "{{device}} {{metric}} is {{value}} ({{event}})", "nested": ["{{rule}}"]}
    assert render_body(body, EVENT) == {
        "text": "tank-1 level is 12.5 (fired)",
        "nested": ["Tank low"],
    }


def test_unknown_placeholders_stay_as_typed() -> None:
    assert render_body({"x": "{{nope}} and {{value}}"}, EVENT) == {"x": "{{nope}} and 12.5"}


def test_body_without_placeholders_is_unchanged() -> None:
    body = {"a": 1, "b": [True, None], "c": "plain"}
    assert render_body(body, EVENT) == body


def test_signature_verifies_with_the_same_secret() -> None:
    raw, headers = webhook_request(
        {"body": {"v": "{{value}}"}, "_event": EVENT, "_secret": "whsec_abc"}, 1795900000.7
    )
    sig = headers["X-IODriven-Signature"]
    t, v1 = (part.split("=", 1)[1] for part in sig.split(","))
    expected = hmac.new(b"whsec_abc", f"{t}.".encode() + raw, hashlib.sha256).hexdigest()
    assert t == "1795900000" and hmac.compare_digest(v1, expected)
    assert signature_header("whsec_abc", 1795900000, raw) == sig
    assert json.loads(raw) == {"v": 12.5}


def test_headers_carry_the_event_and_no_signature_without_a_secret() -> None:
    _, headers = webhook_request({"body": {}, "_event": EVENT}, 0)
    assert headers["X-IODriven-Event"] == "fired"
    assert headers["X-IODriven-Rule-Id"] == "r1"
    assert headers["X-IODriven-Device-Id"] == "d1"
    assert headers["X-IODriven-Delivery-Id"] == "x1"
    assert headers["User-Agent"].startswith("IODriven-Webhook/")
    assert "X-IODriven-Signature" not in headers


def test_internal_keys_are_never_sent() -> None:
    raw, _ = webhook_request(
        {"body": {"a": 1}, "_event": EVENT, "_secret": "s", "url": "https://x"}, 0
    )
    assert json.loads(raw) == {"a": 1}
