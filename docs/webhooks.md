# Receiving IO Driven webhooks

A rule's **Call a webhook** action sends an HTTP `POST` with a JSON body to your URL when the rule fires, clears, runs on a schedule or is run by hand.

## The body

The body is the JSON you typed in the rule. Placeholders are filled in when it's sent:

| Placeholder | Value |
|---|---|
| `{{rule}}` | the rule's name |
| `{{rule_id}}` | the rule's id |
| `{{device}}` | the device that triggered it (its topic name) |
| `{{device_id}}` | that device's id |
| `{{metric}}` | the reading's metric, e.g. `temperature` |
| `{{value}}` | the reading's value |
| `{{event}}` | `fired`, `cleared`, `schedule` or `manual` |
| `{{time}}` | when it happened, ISO 8601 UTC |

A string that is only a placeholder keeps the value's type: `{"temp": "{{value}}"}` sends `{"temp": 31.5}`. Inside longer text the value is written out: `"{{device}} is at {{value}}"`. An unknown name, such as `{{nope}}`, is sent as typed.

Placeholders are empty for events that don't have them; for example, a schedule has no reading.

## Headers

| Header | Meaning |
|---|---|
| `X-IODriven-Event` | same as `{{event}}` |
| `X-IODriven-Rule-Id` | the rule |
| `X-IODriven-Device-Id` | the device, when there is one |
| `X-IODriven-Delivery-Id` | one id per delivery, the same on every retry: use it to ignore duplicates |
| `X-IODriven-Signature` | present once the workspace has a signing secret (below) |
| `User-Agent` | `IODriven-Webhook/1.0` |

Failed deliveries (a 5xx, a timeout or no connection) are retried with backoff. A 4xx counts as delivered and isn't retried. Failures show in **Rules → Failed deliveries**, with a Retry button.

## Checking the signature

An owner or admin creates the signing secret in **Workspace settings → Webhooks**. It's shown once, so store it where your receiver can read it. Once it exists, every webhook carries:

```
X-IODriven-Signature: t=1795900000,v1=5f2b…
```

`v1` is the hex HMAC-SHA256 of `t`, a dot, and the raw request body, keyed with the secret. To check it:

1. Read the raw body bytes before parsing the JSON.
2. Compute `HMAC_SHA256(secret, f"{t}.{raw_body}")` and compare it with `v1` using a constant-time comparison.
3. Reject requests whose `t` is more than 5 minutes from your clock, so an old request can't be replayed.

Python:

```python
import hashlib, hmac, time

def verify(secret: str, header: str, raw_body: bytes, tolerance: int = 300) -> bool:
    parts = dict(p.split("=", 1) for p in header.split(","))
    t, v1 = parts["t"], parts["v1"]
    if abs(time.time() - int(t)) > tolerance:
        return False
    expected = hmac.new(secret.encode(), f"{t}.".encode() + raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, v1)
```

Node.js:

```js
import crypto from "node:crypto";

export function verify(secret, header, rawBody, tolerance = 300) {
  const parts = Object.fromEntries(header.split(",").map((p) => p.split("=")));
  if (Math.abs(Date.now() / 1000 - Number(parts.t)) > tolerance) return false;
  const expected = crypto.createHmac("sha256", secret).update(`${parts.t}.`).update(rawBody).digest("hex");
  return crypto.timingSafeEqual(Buffer.from(expected), Buffer.from(parts.v1));
}
```

**Replace secret** in the same place signs with the new secret straight away. Update your receiver at the same time.

## Where webhooks can go

Only public `http`/`https` addresses. Private, loopback, link-local and cloud-metadata addresses are refused before anything is sent, so a webhook can't reach services inside the server's own network.
