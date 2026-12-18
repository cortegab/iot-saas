"""Writes the IO Driven skill's Custom interaction models (one per locale).

Run: python3 infra/alexa-skill/build_models.py
Then paste each interaction-models/<locale>.json into the Alexa console's
JSON Editor (Build → Custom → Interaction Model → JSON Editor) for that
locale. Intent names must match CARRIERS in backend/src/app/alexa/custom.py.
"""

import json
from pathlib import Path

INVOCATION = "io driven"

# intent -> carrier phrases per language; "{query}" is AMAZON.SearchQuery.
SAMPLES = {
    "en": {
        "AskIntent": ["tell me {query}", "check {query}", "please {query}", "show me {query}",
                      "give me {query}", "let me know {query}", "I want to know {query}"],
        "AskHowIntent": ["how {query}"],
        "AskHowMuchIntent": ["how much {query}", "how many {query}"],
        "AskWhatIntent": ["what {query}", "what's {query}", "what is {query}", "what are {query}"],
        "AskWhichIntent": ["which {query}"],
        "AskIsIntent": ["is {query}"],
        "AskAreIntent": ["are {query}"],
        "AskAnyIntent": ["any {query}"],
        "AskWhyIntent": ["why {query}"],
        "AskWhenIntent": ["when {query}"],
        "AskTurnOnIntent": ["turn on {query}", "switch on {query}", "start {query}"],
        "AskTurnOffIntent": ["turn off {query}", "switch off {query}"],
        "AskSetIntent": ["set {query}", "change {query}"],
    },
    "es": {
        "AskIntent": ["dime {query}", "revisa {query}", "por favor {query}", "muéstrame {query}",
                      "quiero saber {query}", "consulta {query}"],
        "AskHowIntent": ["cómo {query}", "como {query}"],
        "AskHowMuchIntent": ["cuánto {query}", "cuánta {query}", "cuántos {query}"],
        "AskWhatIntent": ["qué {query}", "que {query}"],
        "AskWhichIntent": ["cuál {query}", "cuáles {query}"],
        "AskIsIntent": ["está {query}", "esta {query}"],
        "AskAreIntent": ["están {query}"],
        "AskAnyIntent": ["hay {query}", "hubo {query}"],
        "AskWhyIntent": ["por qué {query}"],
        "AskWhenIntent": ["cuándo {query}"],
        "AskTurnOnIntent": ["enciende {query}", "prende {query}", "activa {query}"],
        "AskTurnOffIntent": ["apaga {query}", "desactiva {query}"],
        "AskSetIntent": ["pon {query}", "ajusta {query}", "cambia {query}"],
    },
}
BUILT_IN = {
    "en": {"AMAZON.YesIntent": [], "AMAZON.NoIntent": [], "AMAZON.HelpIntent": [],
           "AMAZON.StopIntent": [], "AMAZON.CancelIntent": [], "AMAZON.FallbackIntent": [],
           "AMAZON.NavigateHomeIntent": []},
}
BUILT_IN["es"] = BUILT_IN["en"]
LOCALES = {"en-US": "en", "es-US": "es", "es-MX": "es"}


def model(lang: str) -> dict:
    intents = [
        {"name": name, "slots": [{"name": "query", "type": "AMAZON.SearchQuery"}], "samples": s}
        for name, s in SAMPLES[lang].items()
    ]
    intents += [{"name": name, "samples": s} for name, s in BUILT_IN[lang].items()]
    return {
        "interactionModel": {
            "languageModel": {"invocationName": INVOCATION, "intents": intents, "types": []}
        }
    }


if __name__ == "__main__":
    out = Path(__file__).parent / "interaction-models"
    out.mkdir(exist_ok=True)
    for locale, lang in LOCALES.items():
        path = out / f"{locale}.json"
        path.write_text(json.dumps(model(lang), ensure_ascii=False, indent=2) + "\n")
        print("wrote", path)
