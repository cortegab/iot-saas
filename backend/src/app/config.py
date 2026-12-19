"""Application configuration, loaded from the environment via pydantic-settings.

This is the single source of truth for connection details shared by the API
server and the ingestion worker.
"""

from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_PLACEHOLDER_SECRET = "dev-only-change-me"


class Settings(BaseSettings):
    # .env.local is gitignored and, if present, overrides .env — for real
    # secrets that shouldn't join the tracked .env's dev-placeholder values
    # (e.g. a real SMTP password; see backend/.env.local.example).
    model_config = SettingsConfigDict(env_file=(".env", ".env.local"), extra="ignore")

    # PostgreSQL + TimescaleDB — admin/migration URL (role `iot`, superuser).
    # Read only by alembic/env.py. The running app never holds superuser credentials.
    database_url: str = "postgresql+asyncpg://iot:iot_dev_password@timescaledb:5432/iot"

    # PostgreSQL + TimescaleDB — runtime URL (role `iot_app`, NOSUPERUSER NOBYPASSRLS).
    # This is what app/db.py's engine actually uses, so Row-Level Security policies
    # apply unconditionally. See CLAUDE.md §8 for the one-time role bootstrap.
    app_database_url: str = "postgresql+asyncpg://iot_app:iot_app_dev_password@timescaledb:5432/iot"

    # Redis (cache, streams, pub/sub).
    redis_url: str = "redis://redis:6379/0"

    # EMQX / MQTT broker.
    mqtt_host: str = "emqx"
    mqtt_port: int = 1883

    # Auth (JWT access + refresh tokens).
    jwt_secret_key: SecretStr = SecretStr("dev-only-change-me")
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 30

    # EMQX HTTP auth/authz callbacks (app/ingestion/router.py) — shared secret so
    # only EMQX can call them, not arbitrary traffic reaching the api container.
    emqx_auth_shared_secret: SecretStr = SecretStr("dev-only-change-me")
    # EMQX's REST API (app.devices.broker): used to disconnect a device's live
    # session when its credential is rotated or it's disabled or deleted.
    # Empty key = off (the session then lasts until the device reconnects).
    emqx_api_url: str = "http://emqx:18083/api/v5"
    emqx_api_key: str = ""
    emqx_api_secret: SecretStr = SecretStr("")

    # The worker's own MQTT identity. Not a row in `devices` — a fixed system
    # credential with subscribe-only access across every tenant's telemetry
    # topics, special-cased in the EMQX auth callbacks.
    mqtt_worker_username: str = "__worker__"
    mqtt_worker_password: SecretStr = SecretStr("dev-only-change-me")

    # The simulator's MQTT identity (app.devices.simulator; ease-of-use B4),
    # apart from the worker's so the worker still can't publish telemetry:
    # it may only publish readings, status and acks for devices flagged
    # `simulated`, and read their cmd/state. Off (EMQX refuses it, the loop
    # idles) while the password is empty, or the dev placeholder on a public
    # https deployment.
    # Sign in with Google (ease-of-use plan B5): the OAuth client ids an ID
    # token may be for (its `aud`). Public values. Both empty = off.
    google_client_id_web: str = ""
    google_client_id_android: str = ""

    # Account linking (app/oauth): the client secret Amazon Alexa sends to
    # POST /oauth/token (HTTP Basic), the same value as the Alexa console's
    # Account Linking page. Empty = the `alexa` client is off.
    alexa_oauth_client_secret: SecretStr = SecretStr("")
    # How long an Alexa command waits for the device's ack before answering
    # ENDPOINT_UNREACHABLE. Alexa gives the Lambda 8 s in all.
    alexa_ack_timeout_seconds: float = 6.0
    # ChangeReports (app/alexa/events.py): the skill's "Alexa Skill Messaging"
    # client (Alexa console → the skill → Permissions → Send Alexa Events).
    # Both empty = Alexa only learns state when it asks (ReportState).
    alexa_lwa_client_id: str = ""
    alexa_lwa_client_secret: SecretStr = SecretStr("")
    # The AI assistant (app/assistant). Empty key = the assistant is off.
    anthropic_api_key: SecretStr = SecretStr("")
    assistant_model: str = "claude-sonnet-5-5"
    # Questions per workspace per calendar month (web and voice together).
    assistant_monthly_limit: int = 500
    # North America; Europe is api.eu.amazonalexa.com, Far East api.fe.amazonalexa.com.
    alexa_event_gateway_url: str = "https://api.amazonalexa.com/v3/events"

    mqtt_simulator_username: str = "__simulator__"
    mqtt_simulator_password: SecretStr = SecretStr("dev-only-change-me")

    # Storage-path batched writer (app/worker.py) tuning: flush whichever comes
    # first — batch size or flush interval.
    telemetry_batch_size: int = 500
    telemetry_flush_interval_ms: int = 1000
    # Cap on the Redis telemetry stream (XADD MAXLEN ~). Sized to hold about an
    # hour of a database outage at the design load (1,000 devices at one
    # reading every ~5 s is ~200/s, ~720k/h); older entries are trimmed.
    telemetry_stream_maxlen: int = 750_000

    # Live-updates WebSocket (app/realtime/router.py): each socket gets at most
    # one frame per interval, carrying every event since the last one. UI-only
    # latency — actuation never goes through /ws.
    realtime_flush_interval_ms: int = 250

    # Actuator command TTL (CLAUDE.md §4's example) — how long a device should
    # honor a command after `issued_at` before treating it as stale.
    command_default_ttl_seconds: int = 30
    # Minimum gap between two commands to the same actuator, whatever sent
    # them (rules, manual, Run now). Inside it the latest value waits for the
    # gap to end. 0 turns pacing off.
    actuator_min_interval_seconds: float = 2.0

    # Device connection-state threshold (app/devices/): a device with no telemetry
    # more recent than this is shown as "offline" rather than "online". A few
    # multiples of the expected reporting interval (docs/history/PLAN.md's free-tier "1 msg / 5s").
    device_offline_after_seconds: int = 90

    # Browser origins allowed to call the API (app/main.py's CORSMiddleware).
    # Comma-separated. Defaults to the local Next.js dev server; prod sets this
    # to the real frontend origin(s) via CORS_ALLOW_ORIGINS in infra/.env.prod.
    cors_allow_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Notification email delivery (Phase 4). "console" logs the rendered email
    # and sends nothing — the dev/test default, no SMTP server needed. "smtp"
    # sends via aiosmtplib and requires smtp_host (app.notifications.email
    # fails fast at startup if it's blank). A future provider (Resend/SES) is a
    # drop-in behind the same EmailProvider protocol.
    # Public URL of the web app — the base of links sent by email (member
    # invitations, password resets).
    app_base_url: str = "http://localhost:3000"
    # Refuse webhook URLs that resolve to private, loopback, link-local or
    # other non-public addresses (server-side request forgery: an Admin
    # pointing a webhook at the VPS's own services). Off only in tests and a
    # dev box that posts to a local receiver.
    webhook_check_destination: bool = True
    # Firmware releases (firmware/release.py's latest.json + <version>/
    # manifest.json), for over-the-air updates (app.firmware): where the API
    # reads the manifest AND the URL boards download from, so it must be
    # reachable from the boards' network. Empty = app_base_url + "/firmware"
    # (prod: nginx serves infra/firmware there). Dev: this computer's LAN
    # address, e.g. http://192.168.1.82:3000/firmware (release.py --dev).
    firmware_base_url: str = ""
    # Where the public contact form (POST /public/contact) sends enquiries.
    # Empty = the form still answers, and the enquiry is only logged.
    contact_email_to: str = ""
    # Push notifications (app.push): path to the Firebase service-account
    # JSON. Empty: push is off and the worker's push loop does nothing.
    fcm_service_account_file: str = ""
    # Mobile app releases (app.meta, docs/mobile-release.md): apps older than
    # min_mobile_version show "Update required" and link to mobile_update_url.
    min_mobile_version: str = "0.0.0"
    latest_mobile_version: str = ""
    mobile_update_url: str = "https://github.com/cortegab/iot-saas/releases"
    email_provider: Literal["console", "smtp"] = "console"
    email_from: str = "alerts@example.com"
    # Display name shown beside EMAIL_FROM in the recipient's inbox
    # ("IO Driven Platform Alerts <alerts@…>"). Empty = the bare address.
    email_from_name: str = "IO Driven Platform Alerts"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_use_tls: bool = True

    # Rule maintenance loop (app/worker.py's rules_maintenance_loop, Phase 5):
    # how often to checkpoint _rule_states to Redis and re-check every rule's
    # "can it currently evaluate" state for the rule_health realtime event. A
    # hard crash between ticks loses at most this much armed/cooldown/hold
    # progress — best-effort, not full state externalisation (CLAUDE.md §9).
    rules_maintenance_interval_seconds: int = 30
    # app/worker.py's pending_timer_loop: how often to re-evaluate rules whose
    # for_duration hold or clear delay is waiting on the clock, not a reading.
    # Also the worst-case lateness of such a timer.
    rules_pending_timer_interval_seconds: float = 1.0

    # POST /rules/{id}/simulate replay-mode bounds (app/rules/service.py): the
    # widest history window and the most telemetry points it will walk before
    # returning truncated results.
    simulate_replay_max_days: int = 7
    simulate_replay_max_samples: int = 5000

    @property
    def firmware_url(self) -> str:
        return (self.firmware_base_url or f"{self.app_base_url.rstrip('/')}/firmware").rstrip("/")

    def refuse_dev_secrets_in_production(self) -> None:
        """Called at import: a server reachable over https (production) must not
        run with a development placeholder secret. Anyone who has read this
        repository knows it, so it would sign JWTs or admit MQTT clients."""
        base = self.app_base_url.lower()
        if not base.startswith("https://") or "localhost" in base or "127.0.0.1" in base:
            return
        placeholders = [
            name
            for name, value in (
                ("JWT_SECRET_KEY", self.jwt_secret_key),
                ("EMQX_AUTH_SHARED_SECRET", self.emqx_auth_shared_secret),
                ("MQTT_WORKER_PASSWORD", self.mqtt_worker_password),
            )
            if value.get_secret_value() == DEV_PLACEHOLDER_SECRET
        ]
        if placeholders:
            raise RuntimeError(
                f"{', '.join(placeholders)} still {'has' if len(placeholders) == 1 else 'have'} "
                f"the development placeholder; set real secrets for {self.app_base_url}"
            )

    @property
    def alexa_events_enabled(self) -> bool:
        return bool(self.alexa_lwa_client_id and self.alexa_lwa_client_secret.get_secret_value())

    @property
    def google_audiences(self) -> list[str]:
        return [
            c
            for c in (self.google_client_id_web.strip(), self.google_client_id_android.strip())
            if c
        ]

    @property
    def simulator_enabled(self) -> bool:
        secret = self.mqtt_simulator_password.get_secret_value()
        if not secret:
            return False
        base = self.app_base_url.lower()
        public = base.startswith("https://") and "localhost" not in base and "127.0.0.1" not in base
        return not (public and secret == DEV_PLACEHOLDER_SECRET)

    @property
    def cors_allow_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_allow_origins.split(",") if origin.strip()]


settings = Settings()
settings.refuse_dev_secrets_in_production()
