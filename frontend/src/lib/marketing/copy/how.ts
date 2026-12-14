/**
 * How it works (DESIGN.md §10): the four connected steps, the safeguard
 * switches and the FAQ; the home page reuses the steps and the safeguards.
 * `es` is typed against `en`.
 */
import type { Locale } from "@iodriven/shared/i18n";

const en = {
  eyebrow: "How it works",
  title: "Four steps, every time a sensor speaks.",
  lead: "One greenhouse fan, followed from the reading to the record. Each step has technical details for whoever runs the system.",
  homeLead: "Follow one reading from a greenhouse sensor to the fan and back.",
  homeLink: "Details and safeguards →",
  metaTitle: "How it works · IO Driven",
  metaDescription: "Sense, decide, act, confirm: how IO Driven checks every reading the moment it arrives, and the three safeguards that keep relays from flapping.",
  techLabel: "Technical details",
  stepLabel: (n: number, name: string) => `Step ${n}: ${name}`,
  foot: "One example all the way through: a greenhouse bay, its temperature sensor and Fan 1.",
  steps: [
    ["Sense", "A device reports a measurement or state: temperature, tank level, door open or closed.", "MQTT over TLS to an EMQX broker. Each device has its own credential, stored hashed, and can only publish to its own topics. HTTP is available as a fallback."],
    ["Decide", "IO Driven checks the reading against your rules the moment it arrives.", "Rules are held in memory and evaluated before anything is written to the database. No polling and no scheduled jobs sit between a reading and the decision."],
    ["Act", "When the rule says so, it sends a command to the equipment or a notification to people.", "Commands go out with QoS 1 and an expiry time, and the intended state is kept by the broker, so a device that was offline catches up when it reconnects."],
    ["Confirm", "The device confirms it did it, and the event is recorded in the history and on dashboards.", "History goes to TimescaleDB in batches on a separate path, with 1-minute and 1-hour rollups for charts and retention enforced in the database."],
  ] as [string, string, string][],
  visuals: {
    sense: ["Bay 2", "31.2 °C"] as [string, string],
    decide: ["above", "30 °C", "for", "10 s"] as [string, string, string, string],
    act: ["Fan 1 →", "ON"] as [string, string],
    confirm: ["Fan 1 confirmed", "14:02:15"] as [string, string],
  },
  safety: {
    eyebrow: "Safety",
    title: "Built for equipment that can break.",
    homeNote: "Every rule has three safeguards, always on, so noisy sensors don't wear out your relays.",
    homeLink: "See them work on a noisy chart →",
    note: "Sensors are noisy. A plain “above 30 °C, turn on” rule switches a relay on and off dozens of times an hour. Every rule has three safeguards; switch them off to see why.",
    cards: [
      ["Hold time", "The condition must stay true for a while before anything happens. A brief spike is ignored."],
      ["Hysteresis", "It turns on at 30 °C but only resets below 28 °C, so it doesn't flick on and off around one number."],
      ["Minimum interval", "A floor on how often a rule can act, whatever the data does."],
    ] as [string, string][],
    switchDetails: ["must stay above 30 °C for a few readings", "turns off only below 28 °C", "at most one start per half minute"] as [string, string, string],
    switchesLabel: "Safeguards on this chart",
    chart: "Ten minutes of a noisy greenhouse temperature, the 30 °C turn-on line, the 28 °C reset line, and when the fan would run with the safeguards you've chosen",
    onLine: "on 30 °C",
    resetLine: "reset 28 °C",
    fanRow: "Fan",
    count: (switches: number) => `${switches} switch${switches === 1 ? "" : "es"}`,
    cycles: (cycles: number) => `${cycles} on/off cycle${cycles === 1 ? "" : "s"}`,
    in10: "in 10 minutes",
    verdict: { none: "A relay switching like this wears out fast.", some: "Better, but still more switching than the room needs.", all: "The fan runs when it's really needed, and rests otherwise." },
    unknown: "If a sensor goes quiet, nothing switches. Missing data is treated as “unknown”, never as “all clear”.",
    disclaimer: "The safeguards protect equipment from noisy data. They don't replace certified safety systems or the protections built into the equipment itself.",
  },
  faq: {
    eyebrow: "Questions",
    title: "What people ask first.",
    items: [
      ["Do I need to know how to program?", "No. For supported ESP32 boards you install ready-made firmware from the browser, and rules are built from recipes and plain sentences. Developers can write their own firmware against the device contract."],
      ["What happens if the internet drops at the site?", "A device that's offline can't receive commands, and no system can change that. When it reconnects it immediately gets the latest intended state, and commands that are too old expire instead of running late."],
      ["Can I use the sensors and PLCs I already have?", "Sensors that fit a supported board work today, and any device that can send our JSON over MQTT or HTTP can join. Reading PLCs through Modbus or OPC UA with an edge connector on your network is planned."],
      ["Is there a phone app?", "Yes, Android first. It shows dashboards, controls and alerts, sends push notifications, and sets up a new board's Wi-Fi over Bluetooth."],
      ["How long is data kept?", "It depends on your plan. Retention is enforced in the database itself, and long-range charts use minute and hour summaries so history stays fast."],
      ["How is one customer's data kept from another's?", "Every row is tagged with its workspace and protected by Postgres row-level security, so even a bug in a query can't show another workspace's data."],
    ] as [string, string][],
  },
};

export type HowCopy = typeof en;

const es: HowCopy = {
  eyebrow: "Cómo funciona",
  title: "Cuatro pasos, cada vez que un sensor habla.",
  lead: "Un ventilador de invernadero, seguido desde la lectura hasta el registro. Cada paso trae detalles técnicos para quien administra el sistema.",
  homeLead: "Sigue una lectura desde el sensor de un invernadero hasta el ventilador, ida y vuelta.",
  homeLink: "Detalles y protecciones →",
  metaTitle: "Cómo funciona · IO Driven",
  metaDescription: "Medir, decidir, actuar, confirmar: cómo IO Driven revisa cada lectura en cuanto llega, y las tres protecciones que evitan que los relés se desgasten.",
  techLabel: "Detalles técnicos",
  stepLabel: (n, name) => `Paso ${n}: ${name}`,
  foot: "Un solo ejemplo de principio a fin: una nave de invernadero, su sensor de temperatura y el Ventilador 1.",
  steps: [
    ["Medir", "Un dispositivo reporta una medición o un estado: temperatura, nivel del tanque, puerta abierta o cerrada.", "MQTT sobre TLS hacia un broker EMQX. Cada dispositivo tiene su propia credencial, guardada con hash, y solo puede publicar en sus propios topics. HTTP queda como alternativa."],
    ["Decidir", "IO Driven revisa la lectura contra tus reglas en cuanto llega.", "Las reglas viven en memoria y se evalúan antes de escribir nada en la base de datos. Entre una lectura y la decisión no hay consultas periódicas ni tareas programadas."],
    ["Actuar", "Cuando la regla lo indica, envía un comando al equipo o un aviso a las personas.", "Los comandos salen con QoS 1 y un tiempo de expiración, y el broker guarda el estado previsto, así un dispositivo que estuvo sin conexión se pone al día al reconectarse."],
    ["Confirmar", "El dispositivo confirma que lo hizo, y el evento queda en el historial y en los dashboards.", "El historial va a TimescaleDB por lotes en un camino aparte, con agregados de 1 minuto y de 1 hora para las gráficas y la retención aplicada en la base de datos."],
  ],
  visuals: {
    sense: ["Nave 2", "31,2 °C"],
    decide: ["sobre", "30 °C", "durante", "10 s"],
    act: ["Ventilador 1 →", "ENCENDIDO"],
    confirm: ["Ventilador 1 confirmado", "14:02:15"],
  },
  safety: {
    eyebrow: "Protecciones",
    title: "Hecho para equipos que se pueden dañar.",
    homeNote: "Cada regla trae tres protecciones, siempre activas, para que los sensores con ruido no desgasten tus relés.",
    homeLink: "Míralas funcionar en una gráfica con ruido →",
    note: "Los sensores tienen ruido. Una regla simple de “sobre 30 °C, enciende” hace que un relé se encienda y se apague decenas de veces por hora. Cada regla trae tres protecciones; apágalas para ver por qué.",
    cards: [
      ["Tiempo de permanencia", "La condición debe cumplirse durante un rato antes de que pase algo. Un pico breve se ignora."],
      ["Histéresis", "Enciende a 30 °C pero solo se rearma por debajo de 28 °C, así no se prende y apaga alrededor de un solo número."],
      ["Intervalo mínimo", "Un límite a qué tan seguido puede actuar una regla, haga lo que haga el dato."],
    ],
    switchDetails: ["debe mantenerse sobre 30 °C durante varias lecturas", "se apaga solo por debajo de 28 °C", "como máximo un arranque cada medio minuto"],
    switchesLabel: "Protecciones en esta gráfica",
    chart: "Diez minutos de una temperatura de invernadero con ruido, la línea de encendido de 30 °C, la de rearme de 28 °C, y cuándo funcionaría el ventilador con las protecciones elegidas",
    onLine: "enciende 30 °C",
    resetLine: "rearma 28 °C",
    fanRow: "Ventilador",
    count: (switches) => `${switches} ${switches === 1 ? "cambio" : "cambios"}`,
    cycles: (cycles) => `${cycles} ${cycles === 1 ? "ciclo" : "ciclos"} de encendido y apagado`,
    in10: "en 10 minutos",
    verdict: { none: "Un relé que conmuta así se desgasta rápido.", some: "Mejor, pero aún conmuta más de lo que la sala necesita.", all: "El ventilador funciona cuando de verdad hace falta y descansa el resto del tiempo." },
    unknown: "Si un sensor deja de reportar, nada se acciona. Un dato que falta se trata como “desconocido”, nunca como “todo bien”.",
    disclaimer: "Las protecciones cuidan el equipo de los datos con ruido. No reemplazan los sistemas de seguridad certificados ni las protecciones propias del equipo.",
  },
  faq: {
    eyebrow: "Preguntas",
    title: "Lo primero que nos preguntan.",
    items: [
      ["¿Necesito saber programar?", "No. Con las placas ESP32 compatibles instalas un firmware listo desde el navegador, y las reglas se arman con recetas y frases sencillas. Quien desarrolla puede escribir su propio firmware siguiendo el contrato de dispositivo."],
      ["¿Qué pasa si se cae internet en el sitio?", "Un dispositivo sin conexión no puede recibir comandos, y ningún sistema puede cambiar eso. Al reconectarse recibe de inmediato el último estado previsto, y los comandos demasiado viejos expiran en vez de ejecutarse tarde."],
      ["¿Puedo usar los sensores y PLC que ya tengo?", "Los sensores que se conectan a una placa compatible funcionan hoy, y cualquier dispositivo que pueda enviar nuestro JSON por MQTT o HTTP puede sumarse. Leer PLC por Modbus u OPC UA con un conector edge en tu red está planeado."],
      ["¿Hay una app para el teléfono?", "Sí, primero para Android. Muestra dashboards, controles y avisos, envía notificaciones push y configura el Wi-Fi de una placa nueva por Bluetooth."],
      ["¿Cuánto tiempo se guardan los datos?", "Depende de tu plan. La retención se aplica en la propia base de datos, y las gráficas de largo plazo usan resúmenes por minuto y por hora para que el historial siga siendo rápido."],
      ["¿Cómo se separan los datos de un cliente de los de otro?", "Cada fila lleva la marca de su espacio de trabajo y está protegida con row-level security de Postgres, así ni un error en una consulta puede mostrar datos de otro espacio."],
    ],
  },
};

const COPY: Record<Locale, HowCopy> = { en, es };

export function howCopy(locale: Locale): HowCopy {
  return COPY[locale];
}
