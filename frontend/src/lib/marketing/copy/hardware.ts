/**
 * Devices and integrations (/hardware) and Deployment (/deployment), DESIGN.md
 * §10. Statuses follow docs/SCOPE.md: native = Works today, contract = Your
 * firmware, planned = Planned. No prices until billing is real. `es` is
 * typed against `en`.
 */
import type { Locale } from "@iodriven/shared/i18n";
import type { Status } from "./industries";

type Group = { title: string; plain: string; items: [name: string, status: Status, detail: string][] };

const en = {
  hardware: {
    eyebrow: "Devices and integrations",
    title: "Connect what you have, or start with a board.",
    lead: "Grouped by how much you want to do yourself. Protocol names are there when you need them.",
    metaTitle: "Devices and integrations · IO Driven",
    legend: "What the words mean",
    legendItems: {
      native: "built in and in use today",
      contract: "supported by the platform; you write the device side",
      planned: "on the roadmap, not available yet",
    } satisfies Record<Status, string>,
    groups: [
      {
        title: "Ready-made devices",
        plain: "Buy a supported board, install our firmware from the browser, describe the wiring. No code.",
        items: [
          ["ESP32 boards (5 families)", "native", "DevKit, C3, S3, C6 and S2; browser install, Wi-Fi set up from a phone"],
          ["Temperature, humidity, level, motion", "native", "DHT22, DS18B20, HC-SR04, MPU6050"],
          ["Digital inputs and pulse counting", "native", "Door contacts, run state, flow meters, part counters"],
          ["Relays, PWM and servos", "native", "Fans, pumps, dosing, dampers"],
          ["Any 0–3.3 V analog sensor", "native", "pH, pressure, light, current"],
        ],
      },
      {
        title: "Your own devices",
        plain: "If you write firmware, speak our topics and your device is a first-class citizen.",
        items: [
          ["Custom firmware", "contract", "MQTT over TLS, one credential per device"],
          ["Gateways and PLCs over HTTP", "contract", "REST ingest as a fallback"],
          ["Generated Arduino sketch", "native", "A starting point per device"],
        ],
      },
      {
        title: "Existing industrial equipment",
        plain: "A small edge connector on your network will translate and forward, so nothing is opened to the internet.",
        items: [
          ["Modbus RTU/TCP", "planned", "Edge connector, e.g. on a Raspberry Pi"],
          ["OPC UA servers", "planned", "Edge connector, kept on your network"],
          ["Shelly, Tasmota", "planned", "Edge connector translating their MQTT"],
        ],
      },
      {
        title: "Software",
        plain: "Send events where your team already works, or build on the API.",
        items: [
          ["Webhooks", "native", "A POST to your URL, retried when it fails"],
          ["REST API and API keys", "native", "Viewer or Admin, with expiry"],
          ["Email alerts", "native", ""],
          ["Android app with push", "native", "iOS later"],
        ],
      },
    ] satisfies Group[],
  },
  deployment: {
    eyebrow: "Deployment",
    title: "Run it where your data needs to live.",
    lead: "Choose who runs it and where the data sits. Everything else stays the same.",
    metaTitle: "Deployment · IO Driven",
    caption: "Shared cloud, dedicated cloud and on-premise compared",
    cols: [["Shared cloud", "hosted by IO Driven"], ["Dedicated cloud", "run by IO Driven, just for you"], ["On-premise", "run by your team"]] as [string, string][],
    rows: [
      ["Who runs the servers", "IO Driven", "IO Driven", "Your team, on one Linux server with Docker"],
      ["Updates", "Automatic", "Scheduled with you", "You install new versions"],
      ["Backups", "Handled for you", "Handled for you", "Yours, with our restore guide"],
      ["Where data lives", "IO Driven's server, isolated per workspace", "Your own database and broker", "Inside your network"],
      ["Good for", "Getting started the same day", "Security and compliance reviews", "Sites that can't send data out"],
    ] as [string, string, string, string][],
    note: "Same app, same firmware, same devices in all three. Devices move between them without being re-flashed.",
    talk: "Talk to us about dedicated or on-premise",
  },
};

export type HardwareCopy = typeof en;

const es: HardwareCopy = {
  hardware: {
    eyebrow: "Dispositivos e integraciones",
    title: "Conecta lo que tienes, o empieza con una placa.",
    lead: "Agrupado según cuánto quieras hacer tú. Los nombres de protocolos están ahí cuando los necesites.",
    metaTitle: "Dispositivos e integraciones · IO Driven",
    legend: "Qué significan las palabras",
    legendItems: {
      native: "integrado y en uso hoy",
      contract: "la plataforma lo admite; tú haces la parte del dispositivo",
      planned: "en el plan de trabajo, aún no disponible",
    },
    groups: [
      {
        title: "Dispositivos listos",
        plain: "Compra una placa compatible, instala nuestro firmware desde el navegador y describe el cableado. Sin código.",
        items: [
          ["Placas ESP32 (5 familias)", "native", "DevKit, C3, S3, C6 y S2; instalación desde el navegador, Wi-Fi desde el teléfono"],
          ["Temperatura, humedad, nivel, movimiento", "native", "DHT22, DS18B20, HC-SR04, MPU6050"],
          ["Entradas digitales y conteo de pulsos", "native", "Contactos de puerta, estado de marcha, caudalímetros, contadores de piezas"],
          ["Relés, PWM y servos", "native", "Ventiladores, bombas, dosificación, compuertas"],
          ["Cualquier sensor analógico de 0–3,3 V", "native", "pH, presión, luz, corriente"],
        ],
      },
      {
        title: "Tus propios dispositivos",
        plain: "Si escribes firmware, usa nuestros topics y tu dispositivo funciona como cualquier otro.",
        items: [
          ["Firmware propio", "contract", "MQTT sobre TLS, una credencial por dispositivo"],
          ["Gateways y PLC por HTTP", "contract", "Ingesta REST como alternativa"],
          ["Sketch de Arduino generado", "native", "Un punto de partida por dispositivo"],
        ],
      },
      {
        title: "Equipos industriales existentes",
        plain: "Un pequeño conector edge en tu red traducirá y reenviará los datos, sin abrir nada a internet.",
        items: [
          ["Modbus RTU/TCP", "planned", "Conector edge, por ejemplo en una Raspberry Pi"],
          ["Servidores OPC UA", "planned", "Conector edge, dentro de tu red"],
          ["Shelly, Tasmota", "planned", "Conector edge que traduce su MQTT"],
        ],
      },
      {
        title: "Software",
        plain: "Envía eventos adonde ya trabaja tu equipo, o construye sobre la API.",
        items: [
          ["Webhooks", "native", "Un POST a tu URL, que se reintenta si falla"],
          ["API REST y API keys", "native", "Lector o Admin, con vencimiento"],
          ["Avisos por correo", "native", ""],
          ["App de Android con push", "native", "iOS más adelante"],
        ],
      },
    ],
  },
  deployment: {
    eyebrow: "Despliegue",
    title: "Opéralo donde tus datos deban vivir.",
    lead: "Elige quién lo opera y dónde quedan los datos. Todo lo demás es igual.",
    metaTitle: "Despliegue · IO Driven",
    caption: "Nube compartida, nube dedicada y en sitio comparadas",
    cols: [["Nube compartida", "alojada por IO Driven"], ["Nube dedicada", "operada por IO Driven, solo para ti"], ["En sitio", "operada por tu equipo"]],
    rows: [
      ["Quién opera los servidores", "IO Driven", "IO Driven", "Tu equipo, en un servidor Linux con Docker"],
      ["Actualizaciones", "Automáticas", "Programadas contigo", "Instalas tú las versiones nuevas"],
      ["Respaldos", "Por nuestra cuenta", "Por nuestra cuenta", "Tuyos, con nuestra guía de restauración"],
      ["Dónde viven los datos", "Servidor de IO Driven, aislado por espacio de trabajo", "Tu propia base de datos y tu propio broker", "Dentro de tu red"],
      ["Ideal para", "Empezar el mismo día", "Auditorías de seguridad y cumplimiento", "Sitios que no pueden enviar datos afuera"],
    ],
    note: "La misma app, el mismo firmware y los mismos dispositivos en las tres. Los dispositivos pasan de una a otra sin volver a instalar el firmware.",
    talk: "Hablemos de nube dedicada o en sitio",
  },
};

const COPY: Record<Locale, HardwareCopy> = { en, es };

export function hardwareCopy(locale: Locale): HardwareCopy {
  return COPY[locale];
}
