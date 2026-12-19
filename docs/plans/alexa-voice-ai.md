# Alexa + AI assistant — combined plan

Status: approved 2026-12-18 (with Spanish support), in progress. PR 1 = #389, PR 2 = #390, PR 3 = #391, PR 4 = #392, PR 5 = #393, PR 6 stacked on them. Supersedes the 3-PR Alexa-only plan (2026-12-16).

Goal: users control and query the platform by voice, and an AI assistant (Claude Sonnet 5.5)
can **inform** (status, alerts, explanations) and **execute** (actuator commands) — by voice
through Alexa and by text in the web app. Rule/onboarding drafting stays in the web and mobile
apps, where a person can review it.

## Order

| # | PR | Depends on | Ships alone? |
|---|---|---|---|
| 1 | OAuth 2.0 server (multi-client, tenant-bound) | — | no (nothing uses it yet) |
| 2 | Alexa Smart Home: discovery, control, state | 1 | **yes** — "Alexa, turn on fan 1" |
| 3 | Alexa AcceptGrant + ChangeReports | 2 | yes |
| 4 | Assistant core (backend, tools, quotas, audit) | 2 (shared voice/command service) | no |
| 5 | "Ask AI" in the web app (Q&A + rule drafts) | 4 | **yes** |
| 6 | Voice assistant: Custom model added to the same skill (MCS) → assistant | 1, 4 | **yes** |
| later | Onboarding wizard (business → drafts); Alexa alert announcements | 4, 5 / 3 | — |

Why Alexa first: the console and AWS prerequisites are already done, PR 1 is the foundation of
every voice step (and Google Home later), and Smart Home control is deterministic and useful on
its own. The voice assistant (PR 6) needs both halves, so it comes last.

## Decisions carried over (user, 2026-12-16)

1. Last command wins over rules, no pause; document that a rule may flip the actuator back.
2. Only roles that can control actuators (owner, admin — the same gate as
   `POST /devices/{id}/commands`) may link Alexa.
3. Expose every actuator and sensor in the linked tenant; no opt-in switch.
4. Smart Home replies after the device acks (deferred response); `ENDPOINT_UNREACHABLE` when the
   device is offline or the ack times out.

## Adjustments for the AI requirement

- **One skill, two models (multi-capability skill, MCS).** Amazon documents combining the
  Smart Home model and a Custom model in one skill: one account-linking config (mandatory once
  Smart Home is in it), and one Lambda ARN can serve both (route on `directive` vs `session`
  in the request). So the voice assistant is added to the existing IO Driven skill, not a
  second skill. Constraints: a model can't be removed from a published skill and two live
  skills can't be merged — decide MCS before any certification (we're not published, so fine);
  certification must pass both models' tests; no paid skill / in-skill purchases; each locale
  needs both models (es-US / es-MX later means two models per locale).
- **The OAuth server still supports several clients** (`alexa` now, `google-home` later), each
  with its own redirect allowlist and allowed scopes. Not a single hard-coded client.
- **Tokens are bound to user + tenant + scopes.** Our normal JWTs pick the tenant per request
  via `X-Tenant-Id`; Alexa can't send that header, so the consent page asks which tenant to
  link (if the user has several) and stores it on the grant. Scopes: `devices:control` (Smart
  Home, already entered in the console) and `assistant:use` (PR 6). Because both models share
  one account link, **add `assistant:use` to the console's scope list now**, before anyone
  links, so nobody has to unlink and relink when PR 6 ships; PR 1 accepts it and nothing uses it
  until PR 6.
- **One shared "voice-facing" service** (PR 2) used by Alexa *and* by the AI tools: list
  endpoints, read state, send a command and await its ack. The AI never gets its own command
  path.
- **Commands record where they came from**: a `source` column on `commands`
  (`rule` / `dashboard` / `alexa` / `assistant` / `api`), shown in the command log
  ("Turned on by Alexa — Cesar").
- **State comes from the sensor-health table** (`health.last_value` / `last_seen_at`), which
  already holds the last reading per metric, instead of a new Redis cache. Stale → Alexa
  `ENDPOINT_UNREACHABLE` / the assistant says "no recent reading" (stale is unknown, never a value).
- **Both models go through the same Lambda** (`iodriven-alexa`), which forwards to
  `/alexa/directive` (Smart Home) or `/alexa/assistant` (Custom). Amazon's FAQ suggests separate
  endpoints are also allowed, but one Lambda is the documented pattern and keeps one place to
  verify requests.

## Spanish (required)

Spanish is a requirement, not a later extra. Every PR is built for it:
- **Skill locales:** en-US now, then es-US and es-MX (each locale needs both the Smart Home and
  the Custom model, MCS rule). Account linking and the Lambda are shared across locales.
- **OAuth consent page and Connected apps (PR 1):** en + es strings, like the rest of the web.
- **Discovery (PR 2):** device and actuator names are the tenant's own text (sent as is).
  Capability labels we generate (RangeController / ModeController `friendlyNames`, mode
  values) are sent for **every** supported locale (`en-US`, `es-US`, `es-MX`) in one
  discovery response, using Alexa's built-in asset ids where one exists (e.g.
  `Alexa.Setting.Temperature`) and our own en/es text otherwise.
- **Spoken text (PR 2 errors, PR 6 answers):** chosen from the request's `locale`
  (`es-*` → Spanish), falling back to the user's saved locale. The assistant's voice prompt
  answers in that language; glossary rule from the i18n plan applies (keep IoT jargon users
  know).
- **Custom model (PR 6):** an interaction model per locale (catch-all intent + sample
  utterances in Spanish: "Alexa, pídele a IO Driven …" / "Alexa, pregúntale a IO Driven …").

## PR 1 — OAuth 2.0 authorization-code server

Backend (new module `app/oauth/`: router, service, models, schemas, deps):
- `oauth_clients` config (env-driven, not a table): `client_id`, hashed secret
  (`ALEXA_OAUTH_CLIENT_SECRET`), redirect allowlist, allowed scopes. `alexa` client with the
  three exact redirect URLs (vendor `MYNWLISIRJUWZ`) saved in memory/console.
- Tables (Alembic, each with `tenant_id` + RLS + `iot_app` grants in the same migration):
  - `oauth_grants` — user_id, tenant_id, client_id, scopes, created/revoked_at.
  - `oauth_codes` — sha256(code), grant_id, redirect_uri, expires_at (≤ 5 min), used_at.
  - `oauth_tokens` — sha256(access), sha256(refresh), grant_id, expires_at; refresh rotation
    with family revocation (same pattern as `refresh_tokens`).
- `POST /oauth/authorize/consent` (signed-in user, from the web page) → validates client,
  redirect_uri, scope, state, role ≥ admin in the chosen tenant → returns the redirect URL
  with `code`.
- `POST /oauth/token` (HTTP Basic client auth): `authorization_code` and `refresh_token`
  grants; access token TTL 3600 s; errors per RFC 6749 (`invalid_grant`, …).
- `GET /oauth/grants`, `DELETE /oauth/grants/{id}` — list/revoke linked apps (revoking kills
  its tokens).
- Dependency `require_oauth_scope(scope)` → `TenantContext` from an OAuth access token (sets
  the RLS tenant context the same way `require_tenant_context` does). Never a raw engine.

Web:
- `/oauth/authorize` page (signed in, else login then back): app name, what it can do, tenant
  picker, Allow / Cancel. DESIGN.md patterns, en + es strings.
- Settings → "Connected apps": list + Disconnect.

Tests: code single-use + expiry, redirect mismatch, wrong secret, viewer refused, refresh
rotation + replay revokes family, revoked grant → 401, tenant A token can't read tenant B
(real RLS).

After deploy (user): put `ALEXA_OAUTH_CLIENT_SECRET` on the VPS (+ nginx reload), confirm the
console Account Linking values.

## PR 2 — Alexa Smart Home

- `app/voice/service.py` (shared): `list_devices(tenant)`, `actuator_state(device, key)`,
  `command_and_wait(device, actuator, value, source, user)` → publishes via the existing
  manual-command path, polls for the ack (6 s, `ALEXA_ACK_TIMEOUT_SECONDS`), returns acked /
  timeout / offline. Answered synchronously inside Alexa's 8 s window, not as a deferred
  response, so PR 2 doesn't need PR 3's event-gateway tokens.
- `app/alexa/`: `POST /alexa/directive` (called by the Lambda with the user's OAuth token):
  Discovery (actuators → PowerController / RangeController / ModeController by catalog type;
  sensors → TemperatureSensor or RangeController read-only), control directives, ReportState.
- `commands.source` column + migration; command log shows it.
- Lambda `iodriven-alexa` (us-east-1): thin proxy, forwards the directive + token, returns the
  response. Code in `infra/alexa-lambda/`.
- Docs: user page — what you can say, offline behaviour, "a rule may flip it back".

## PR 3 — AcceptGrant + ChangeReports

- AcceptGrant: store Alexa's per-user event-gateway tokens (table with tenant_id + RLS, secrets
  encrypted).
- Worker → Redis → API publisher sends ChangeReports to the Alexa Event Gateway when an
  actuator's acked state changes (not on every sensor reading; rate-limited). Off the hot path.

## PR 4 — Assistant core (backend)

- `app/assistant/`: Anthropic SDK, `claude-sonnet-5-5`, prompt-cached system prompt (schema,
  catalog, recipes), strict tools, `fallbacks: "default"`.
- Tools, all through existing services under the caller's tenant context:
  read — `list_devices`, `get_device_state`, `list_alerts`, `explain_rule_firing`,
  `get_metric_summary` (rollups only), `list_rules`; act — `request_actuator_command`
  (parked in Redis 5 min; `POST /assistant/actions/{id}/confirm` sends it via
  `voice.command_and_wait`, source "assistant"). Rule drafting (`propose_rule`) moved to
  PR 5, next to the rule editor that shows the draft.
- `assistant_requests` table (tenant_id + RLS): one row per question, tokens only (no
  question/answer text kept); `ASSISTANT_MONTHLY_LIMIT` per workspace (default 500).
  Conversations live in Redis for 30 min.
- No credentials ever in prompts. Off the hot path (API process only).

## PR 5 — "Ask AI" in the web app

- Panel: questions about the tenant ("how is greenhouse 2?", "why did the fan turn on?"),
  commands with a Confirm button.
- Rules: the `suggest_rule` tool picks one of the editor's recipes, checks the device,
  metric and actuator, and returns `/rules/new?recipe=…&device=…&metric=…&actuatorDevice=…
  &actuator=…&value=…`; the page shows **Open in rule editor** and the person saves there
  (all the editor's validation and anti-flapping defaults apply). Free-form rule trees can
  come later.
- en + es; generated API types.

## PR 6 — Voice assistant (Custom model)

- Upgrade the IO Driven skill to a multi-capability skill: add a Custom interaction model
  (invocation name "io driven"), same account link, same Lambda ARN. Requests with `session`
  are routed by the Lambda to `POST /alexa/assistant`; scope `assistant:use` required.
- `AMAZON.SearchQuery` drops its carrier word, so each carrier ("how", "turn on", "cómo",
  "enciende", …) is its own intent and `app/alexa/custom.py` puts the word back per
  language. Models generated by `infra/alexa-skill/build_models.py`. Users say "Alexa, ask
  IO Driven …"; the assistant answers in short spoken sentences.
- Optional later: `Alexa.CustomIntent` on discovered devices, so some custom phrases work with
  the device's name and no "ask IO Driven".
- Progressive response ("Checking…") and `effort: low` to fit Alexa's ~8 s limit.
- Actuator commands: the assistant states what it will do, Alexa asks "Should I?", runs only
  on yes. Session keeps the conversation for follow-ups.
- Later: es-US / es-MX locale.

## Costs

Lambda and Alexa: ≈ $0 (free tier). Assistant: ≈ 1–2 ¢ per question / rule draft on Sonnet
5.5 with caching; gated by plan quota.
