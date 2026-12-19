# Amazon Alexa

Control and check your IO Driven devices by voice. Works in English (US) now; Spanish
(US and Mexico) follows once those skill locales are published.

## Linking

1. In the Alexa app, find the **IO Driven** skill and enable it.
2. Sign in to IO Driven, choose the workspace, and press **Allow**. Only owners and admins can
   link a workspace, because Alexa can switch actuators.
3. Alexa discovers your devices. Ask "Alexa, discover devices" ("Alexa, busca dispositivos")
   after you add a device, an actuator or a sensor.

To unlink, disable the skill in the Alexa app, or in IO Driven open **Settings → Connected
apps** and press **Disconnect**. Removing someone from a workspace stops their link at once.

## What Alexa sees

Everything in the linked workspace that is not disabled:

| In IO Driven | In Alexa | Named |
|---|---|---|
| On/off actuator | Switch | "Greenhouse 1 Fan" (device + actuator) |
| Actuator with a fixed list of values | Device with modes | "Greenhouse 1 Valve" |
| Number actuator | Device with a 0–100 setting | "Greenhouse 1 Dimmer" |
| A device's sensors | One sensor device | "Greenhouse 1" |

A temperature in °C or °F is Alexa's temperature reading; other numbers and on/off readings
are named after the metric.

## What you can say

| English | Español |
|---|---|
| "Alexa, turn on Greenhouse 1 Fan" | "Alexa, enciende Greenhouse 1 Fan" |
| "Alexa, is Greenhouse 1 Fan on?" | "Alexa, ¿está encendido Greenhouse 1 Fan?" |
| "Alexa, set Greenhouse 1 Valve to half" | "Alexa, pon Greenhouse 1 Valve en half" |
| "Alexa, set Greenhouse 1 Dimmer to 40" | "Alexa, pon Greenhouse 1 Dimmer en 40" |
| "Alexa, what's the temperature in Greenhouse 1?" | "Alexa, ¿cuál es la temperatura de Greenhouse 1?" |

Device and actuator names are yours; short, distinct names work best by voice.

## Asking the assistant

The same skill also reaches the IO Driven assistant (when your company has it switched on):
start with **"Alexa, ask IO Driven …"** ("Alexa, pídele a IO Driven …" / "Alexa, pregúntale a
IO Driven …"), or **"Alexa, open IO Driven"** and then ask.

| English | Español |
|---|---|
| "Alexa, ask IO Driven how warm is greenhouse one" | "Alexa, pregúntale a IO Driven cómo está el invernadero uno" |
| "Alexa, ask IO Driven are there any alerts today" | "Alexa, pregúntale a IO Driven si hay alertas hoy" |
| "Alexa, ask IO Driven to turn on the fan in greenhouse one" | "Alexa, pídele a IO Driven que encienda el ventilador del invernadero uno" |

- **It asks before it acts.** For a command it says what it will do and waits for **"yes"**
  ("sí"); "no" cancels. Then it says whether the device confirmed.
- After an answer you can keep asking without "Alexa, ask IO Driven" again, until you say
  "stop" or stay silent.
- Questions count toward the workspace's monthly assistant questions (shown on the
  Assistant page). Answers come from AI and can be wrong.

## Expected behaviour

- **Alexa answers after the device confirms.** If the device is offline or doesn't confirm
  within a few seconds, Alexa says it isn't responding, and nothing is sent. This is the 2 s
  actuator guarantee's known boundary: a command can't reach a device that isn't connected.
- **A rule can switch it back.** A voice command is like pressing the button on the
  dashboard: the last command wins, and a rule whose condition still holds can change the
  actuator again.
- **Old readings aren't reported.** A sensor that hasn't reported recently counts as unknown,
  so Alexa says it has no reading rather than giving an old value.
- **Number actuators go from 0 to 100.** Templates don't record a range yet, so Alexa offers
  0–100 for every number actuator; the firmware still enforces its own limits.
- **The Alexa app follows changes made elsewhere.** When a rule or the dashboard switches an
  actuator and the device confirms, IO Driven tells Alexa, so the Alexa app shows the new state.
  (Sensor readings are fetched when you ask, not pushed.)
- The command log shows voice commands as **By voice (Alexa)**.
