"""Pydantic schemas for telemetry ingestion (MQTT + HTTP fallback + EMQX
HTTP auth/authz callbacks). MQTT payloads and the HTTP fallback body are
untrusted input (CLAUDE.md §7) — both are validated here before anything
downstream sees them.
"""

from pydantic import BaseModel, Field, field_validator

from app.shared.topics import TOPIC_SEGMENT_PATTERN

# Status diagnostics are best-effort: a too-long or odd value is trimmed or
# dropped, never a reason to lose the message's `online` state.
MAX_FAULTS = 8
MAX_FAULT_LEN = 80
MAX_REASON_LEN = 32
OTA_STATES = {"downloading", "restarting", "failed", "rolled_back"}
MAX_OTA_ERROR_LEN = 160


# Above this a timestamp can only be milliseconds (1e12 s is the year 33658).
MILLISECONDS_THRESHOLD = 1e12


def normalize_timestamp(v: object) -> object:
    """Unix seconds as sent, fractional seconds kept, milliseconds (what
    JavaScript's Date.now() gives) divided down. Anything else is left for
    the float check to accept or refuse."""
    if isinstance(v, bool):
        return None
    if isinstance(v, int | float) and v > MILLISECONDS_THRESHOLD:
        return v / 1000
    return v


class TelemetryPayload(BaseModel):
    """The device-facing telemetry payload (CLAUDE.md §4). `timestamp` is Unix
    seconds (fractional allowed, milliseconds recognised) and optional —
    ingestion stamps server time when absent. NaN and ±Infinity are refused:
    a non-finite reading would poison rollups and could fire or clear a rule.
    """

    value: float = Field(allow_inf_nan=False)
    timestamp: float | None = Field(default=None, allow_inf_nan=False)

    _ts = field_validator("timestamp", mode="before")(normalize_timestamp)


class StatusPayload(BaseModel):
    """The device-facing health-snapshot payload on the reserved
    {tenant}/{device}/status topic (CLAUDE.md §4) — both a periodic
    self-report and the device's own Last-Will payload (retained `online:
    false` on ungraceful disconnect). `timestamp` is informational only: the
    platform always stamps its own receive time for staleness math, since an
    LWT's payload is fixed at connect time and can't reflect the actual
    disconnect moment.
    """

    online: bool
    rssi: int | None = None
    battery_pct: int | None = None
    uptime_s: int | None = None
    fw_version: str | None = None
    timestamp: int | None = None
    # Diagnostics (generic firmware 0.14.0+; all optional): why the chip last
    # restarted ("crash", "task_wdt", "brownout", ... firmware/src/diag.h),
    # boots since install, free heap now and its low-water mark (bytes),
    # Wi-Fi rejoins since boot, and the sensors not answering right now.
    reset_reason: str | None = None
    boot_count: int | None = None
    heap_free: int | None = None
    heap_min: int | None = None
    wifi_reconnects: int | None = None
    faults: list[str] | None = None
    # An over-the-air update's progress (firmware 1.0.0+, firmware/src/ota.h):
    # {"version", "state": downloading | restarting | failed | rolled_back,
    # "error"}. Absent when there's nothing to say.
    ota: dict[str, str] | None = None
    # The update keys this firmware trusts (1.0.1+): ids of its built-in
    # public keys (firmware/ota_keys.py). The platform offers an update only
    # when the key that signed it is among them.
    ota_keys: list[str] | None = None

    @field_validator("ota_keys", mode="before")
    @classmethod
    def _ota_keys(cls, v: object) -> object:
        if not isinstance(v, list):
            return None
        return [k[:32] for k in v if isinstance(k, str) and k][:4]

    @field_validator("ota", mode="before")
    @classmethod
    def _ota(cls, v: object) -> object:
        if not isinstance(v, dict):
            return None
        version, state, error = v.get("version"), v.get("state"), v.get("error")
        if not isinstance(version, str) or not isinstance(state, str) or state not in OTA_STATES:
            return None
        out = {"version": version[:MAX_REASON_LEN], "state": state}
        if isinstance(error, str) and error:
            out["error"] = error[:MAX_OTA_ERROR_LEN]
        return out

    @field_validator("reset_reason", mode="before")
    @classmethod
    def _short_reason(cls, v: object) -> object:
        return v[:MAX_REASON_LEN] if isinstance(v, str) else None

    @field_validator("boot_count", "heap_free", "heap_min", "wifi_reconnects", mode="before")
    @classmethod
    def _count(cls, v: object) -> object:
        return v if isinstance(v, int) and not isinstance(v, bool) and 0 <= v < 2**31 else None

    @field_validator("faults", mode="before")
    @classmethod
    def _faults(cls, v: object) -> object:
        if not isinstance(v, list):
            return None
        return [f[:MAX_FAULT_LEN] for f in v if isinstance(f, str) and f][:MAX_FAULTS]


class IngestRequest(BaseModel):
    """Body for the HTTP REST ingest fallback. The device itself is identified
    by its Basic-auth credentials, not by anything in the body.
    """

    metric: str = Field(min_length=1, max_length=100, pattern=TOPIC_SEGMENT_PATTERN)
    value: float = Field(allow_inf_nan=False)
    timestamp: float | None = Field(default=None, allow_inf_nan=False)

    _ts = field_validator("timestamp", mode="before")(normalize_timestamp)


class EmqxAuthenticateRequest(BaseModel):
    username: str
    password: str


class EmqxAuthenticateResponse(BaseModel):
    result: str  # "allow" | "deny"
    is_superuser: bool = False


class EmqxAuthorizeRequest(BaseModel):
    username: str
    topic: str
    action: str  # "publish" | "subscribe"


class EmqxAuthorizeResponse(BaseModel):
    result: str  # "allow" | "deny"
