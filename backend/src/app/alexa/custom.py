"""The skill's Custom model: "Alexa, ask IO Driven …" → the AI assistant
(docs/plans/alexa-voice-ai.md, PR 6). Same skill as the Smart Home model
(multi-capability skill), same account link, same Lambda.

- AskIntent (AMAZON.SearchQuery) → assistant.ask on the voice channel, in the
  request's language (es-* → Spanish).
- A proposed command waits in the session; AMAZON.YesIntent confirms it,
  AMAZON.NoIntent drops it. Nothing runs without the yes.
- A progressive response ("One moment…") is sent first, so the wait for
  Claude isn't silent.

Every outcome is spoken: the assistant being off, out of questions or
unavailable is an answer, not an HTTP error.
"""

import asyncio
import logging
from typing import Any
from urllib.parse import urlparse

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.assistant import service as assistant
from app.oauth.service import OAuthPrincipal
from app.voice import service as voice

log = logging.getLogger(__name__)

Json = dict[str, Any]

_TEXT = {
    "en": {
        "launch": "What would you like to know about {workspace}?",
        "reprompt": "You can ask how a device is doing, or ask me to switch something.",
        "help": "Ask me things like: how warm is greenhouse one, or any alerts today. "
        "I'll ask before I switch anything.",
        "fallback": "Sorry, I didn't catch that. Try: how is greenhouse one?",
        "bye": "Goodbye.",
        "wait": "One moment.",
        "nothing_pending": "There's nothing waiting for a yes. What would you like to know?",
        "cancelled": "Okay, I won't change it.",
        "expired": "That request expired. Ask again.",
        "acked": "Done.",
        "timeout": "The device didn't confirm the change.",
        "offline": "The device is offline, so I didn't send anything.",
        "not_found": "That actuator no longer exists.",
        "invalid": "The device doesn't take that value.",
        "off": "The IO Driven assistant isn't switched on for your company yet.",
        "quota": "Your workspace has used its assistant questions for this month.",
        "unavailable": "The assistant isn't available right now. Try again in a minute.",
        "more": "Anything else?",
    },
    "es": {
        "launch": "¿Qué quieres saber de {workspace}?",
        "reprompt": "Puedes preguntar cómo está un dispositivo o pedirme que encienda algo.",
        "help": "Pregúntame cosas como: qué temperatura hay en el invernadero uno, o si hubo "
        "alertas hoy. Antes de cambiar algo te pido confirmación.",
        "fallback": "Perdón, no te entendí. Prueba: ¿cómo está el invernadero uno?",
        "bye": "Hasta luego.",
        "wait": "Un momento.",
        "nothing_pending": "No hay nada esperando confirmación. ¿Qué quieres saber?",
        "cancelled": "De acuerdo, no lo cambio.",
        "expired": "Esa solicitud expiró. Vuelve a pedirlo.",
        "acked": "Listo.",
        "timeout": "El dispositivo no confirmó el cambio.",
        "offline": "El dispositivo está desconectado, así que no envié nada.",
        "not_found": "Ese actuador ya no existe.",
        "invalid": "El dispositivo no acepta ese valor.",
        "off": "El asistente de IO Driven todavía no está activado para tu empresa.",
        "quota": "Tu espacio ya usó sus preguntas del asistente de este mes.",
        "unavailable": "El asistente no está disponible ahora. Inténtalo en un minuto.",
        "more": "¿Algo más?",
    },
}


# AMAZON.SearchQuery needs a carrier phrase and drops it from the slot value
# ("how warm is it" arrives as "warm is it"), so each meaningful carrier is
# its own intent and the handler puts the word back, per language. The
# interaction models in infra/alexa-skill/ use the same names.
CARRIERS: dict[str, dict[str, str]] = {
    "AskIntent": {"en": "", "es": ""},
    "AskHowIntent": {"en": "how", "es": "cómo"},
    "AskHowMuchIntent": {"en": "how much", "es": "cuánto"},
    "AskWhatIntent": {"en": "what", "es": "qué"},
    "AskWhichIntent": {"en": "which", "es": "cuál"},
    "AskIsIntent": {"en": "is", "es": "está"},
    "AskAreIntent": {"en": "are", "es": "están"},
    "AskAnyIntent": {"en": "any", "es": "hay"},
    "AskWhyIntent": {"en": "why", "es": "por qué"},
    "AskWhenIntent": {"en": "when", "es": "cuándo"},
    "AskTurnOnIntent": {"en": "turn on", "es": "enciende"},
    "AskTurnOffIntent": {"en": "turn off", "es": "apaga"},
    "AskSetIntent": {"en": "set", "es": "pon"},
}


def _lang(locale: str) -> str:
    return "es" if locale.lower().startswith("es") else "en"


def _say(
    text: str, *, end: bool, reprompt: str | None = None, attributes: Json | None = None
) -> Json:
    response: Json = {
        "outputSpeech": {"type": "PlainText", "text": text[:8000]},
        "shouldEndSession": end,
    }
    if reprompt and not end:
        response["reprompt"] = {"outputSpeech": {"type": "PlainText", "text": reprompt}}
    return {"version": "1.0", "sessionAttributes": attributes or {}, "response": response}


def _trusted_api_endpoint(endpoint: str) -> bool:
    """Only Amazon's Alexa API hosts get the progressive-response call."""
    parsed = urlparse(endpoint)
    host = parsed.hostname or ""
    return parsed.scheme == "https" and (
        host == "api.amazonalexa.com" or host.endswith(".amazonalexa.com")
    )


async def _progressive(event: Json, text: str) -> None:
    system = (event.get("context") or {}).get("System") or {}
    endpoint, token = system.get("apiEndpoint"), system.get("apiAccessToken")
    request_id = (event.get("request") or {}).get("requestId")
    if not (isinstance(endpoint, str) and token and request_id and _trusted_api_endpoint(endpoint)):
        return
    try:
        async with httpx.AsyncClient(timeout=2) as http:
            await http.post(
                f"{endpoint.rstrip('/')}/v1/directives",
                json={
                    "header": {"requestId": request_id},
                    "directive": {"type": "VoicePlayer.Speak", "speech": text},
                },
                headers={"Authorization": f"Bearer {token}"},
            )
    except httpx.HTTPError as exc:
        log.info("alexa progressive response failed: %s", exc)


async def handle(session: AsyncSession, principal: OAuthPrincipal, event: Json) -> Json:
    request = event.get("request") or {}
    attributes: Json = dict((event.get("session") or {}).get("attributes") or {})
    lang = _lang(str(request.get("locale") or "en-US"))
    text = _TEXT[lang]
    kind = request.get("type")

    if kind == "LaunchRequest":
        workspace = await _workspace(session, principal)
        return _say(
            text["launch"].format(workspace=workspace),
            end=False,
            reprompt=text["reprompt"],
            attributes=attributes,
        )
    if kind == "SessionEndedRequest":
        return {"version": "1.0", "response": {}}
    if kind != "IntentRequest":
        return _say(text["fallback"], end=False, reprompt=text["reprompt"], attributes=attributes)

    intent = request.get("intent") or {}
    name = intent.get("name")
    if name in ("AMAZON.StopIntent", "AMAZON.CancelIntent"):
        return _say(text["bye"], end=True)
    if name == "AMAZON.HelpIntent":
        return _say(text["help"], end=False, reprompt=text["reprompt"], attributes=attributes)
    if name in ("AMAZON.YesIntent", "AMAZON.NoIntent"):
        return await _decide(session, principal, attributes, text, yes=name == "AMAZON.YesIntent")
    if name not in CARRIERS:
        return _say(text["fallback"], end=False, reprompt=text["reprompt"], attributes=attributes)

    slots = intent.get("slots") or {}
    heard = str((slots.get("query") or {}).get("value") or "").strip()
    question = f"{CARRIERS[name][lang]} {heard}".strip() if heard else ""
    if not question:
        return _say(text["fallback"], end=False, reprompt=text["reprompt"], attributes=attributes)

    progressive = asyncio.create_task(_progressive(event, text["wait"]))
    try:
        result = await assistant.ask(
            session,
            principal.tenant_id,
            principal.user_id,
            question=question,
            conversation_id=attributes.get("conversation_id"),
            channel="alexa",
            locale=lang,
            can_control=True,  # the link itself requires owner or admin
        )
    except assistant.AssistantOffError:
        return _say(text["off"], end=True)
    except assistant.AssistantQuotaError:
        return _say(text["quota"], end=True)
    except assistant.AssistantUnavailableError:
        return _say(text["unavailable"], end=True)
    finally:
        await progressive

    attributes["conversation_id"] = result.conversation_id
    if result.pending_action is not None:
        attributes["pending_action"] = result.pending_action.id
        # The answer already asks for confirmation (system prompt).
        return _say(
            result.answer, end=False, reprompt=result.pending_action.summary, attributes=attributes
        )
    attributes.pop("pending_action", None)
    return _say(result.answer, end=False, reprompt=text["more"], attributes=attributes)


async def _decide(
    session: AsyncSession,
    principal: OAuthPrincipal,
    attributes: Json,
    text: dict[str, str],
    *,
    yes: bool,
) -> Json:
    action_id = attributes.pop("pending_action", None)
    if not action_id:
        return _say(
            text["nothing_pending"], end=False, reprompt=text["reprompt"], attributes=attributes
        )
    if not yes:
        return _say(
            text["cancelled"] + " " + text["more"],
            end=False,
            reprompt=text["more"],
            attributes=attributes,
        )
    result = await assistant.confirm_action(
        session,
        principal.tenant_id,
        principal.user_id,
        str(action_id),
        conversation_id=attributes.get("conversation_id"),
        timeout=5.0,
    )
    if result is None:
        return _say(text["expired"], end=False, reprompt=text["reprompt"], attributes=attributes)
    return _say(
        text[result.outcome] + " " + text["more"],
        end=False,
        reprompt=text["more"],
        attributes=attributes,
    )


async def _workspace(session: AsyncSession, principal: OAuthPrincipal) -> str:
    return await voice.workspace_name(session, principal.tenant_id)
