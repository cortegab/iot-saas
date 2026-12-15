/**
 * The role pages (/for/…, DESIGN.md §10). Claims follow docs/SCOPE.md:
 * webhooks are not described as signed and planned connectors say planned.
 * `es` is typed against `en`.
 */
import type { Locale } from "@iodriven/shared/i18n";
import type { RoleSlug } from "./common";

type Role = {
  eyebrow: string;
  title: string;
  points: [string, string][];
  metaDescription: string;
};

const en = {
  pointsLabel: "What you get",
  dayTitle: "A day with IO Driven",
  day: [
    ["06:30", "Morning check: all six bays in range on the dashboard."],
    ["13:48", "Bay 2 passes 30 °C and stays there. The fan turns on by itself."],
    ["15:10", "Back under 28 °C. Fan off. Both moments are in the history."],
    ["22:15", "Cold room door open for 5 minutes. The night shift gets a push alert."],
    ["22:17", "Door closed. The alert clears on its own."],
  ] as [string, string][],
  projectTitle: "How a project goes",
  project: [
    ["Create the client's workspace", "Invite the client as a viewer or admin."],
    ["Install the boards", "Firmware from the browser; Wi-Fi set from a phone with a QR code."],
    ["Write the rules and scenes", "Start from recipes; every rule has the three safeguards."],
    ["Hand over Simple view", "No templates, topics or credentials on the client's screen."],
    ["Support remotely", "Health, faults and history, from your own login."],
  ] as [string, string][],
  integratorCardsTitle: "Built for the way you work",
  integratorCards: [
    ["A workspace per client", "Each client's devices, rules and people are kept apart. Switch between clients from one account."],
    ["Simple view for clients", "Clients see their areas, readings and on/off switches in everyday words. No templates, no topics, no credentials."],
    ["Scene buttons", "Turn a rule into a button, like “Start irrigation” or “Night mode”, that clients can press on a dashboard or in the app."],
    ["Remote support", "Device health, restart reasons and failed deliveries show you what went wrong before you drive out to the site."],
    ["Their existing equipment", "Devices that can send our JSON join today. Modbus and OPC UA through a small edge connector on site are planned."],
    ["Their data where they need it", "Shared cloud for small sites, a dedicated instance for a security review, or on-premise. Devices move without new firmware."],
  ] as [string, string][],
  devTitle: "The parts you build against",
  devBlocks: [
    ["Device contract", "MQTT over TLS, one credential per device, each device limited to its own topics.", "{tenant}/{device}/{metric}         telemetry\n{tenant}/{device}/cmd/{actuator}   command (QoS 1)\n{tenant}/{device}/state/{actuator} desired state (retained)\n{tenant}/{device}/ack/{actuator}   acknowledgement\n{tenant}/{device}/status           health (retained, Last Will)"],
    ["Payloads", "Small JSON. Timestamps are optional: the server stamps its own time if absent. Commands carry an expiry.", "→ {\"value\": 27.4, \"timestamp\": 1770001111}\n← {\"value\": true, \"issued_at\": 1770001111,\n   \"ttl\": 30, \"command_id\": \"uuid\"}"],
    ["REST API and webhooks", "API keys with Viewer or Admin scope and an expiry. A rule's webhook POSTs the event, device and value to your URL, with retries.", "GET  /devices\nPOST /rules\nAuthorization: Bearer iot_…"],
    ["Ready-made firmware", "Prebuilt firmware for five ESP32 board families, installed from the browser and configured by wiring, not code.", "ESP32 · ESP32-C3 · ESP32-S3\nESP32-C6 · ESP32-S2"],
  ] as [string, string, string][],
  cta: {
    "site-teams": ["Create a workspace", "Try a rule first"],
    integrators: ["Talk to an automation specialist", "See the integrations"],
    developers: ["Create a workspace", "See devices and integrations"],
  } satisfies Record<RoleSlug, [string, string]>,
  roles: {
    "site-teams": {
      eyebrow: "For site teams",
      title: "See your site at a glance. Let the routine run itself.",
      points: [
        ["Dashboards and phone alerts", "Every reading on one screen, and a push notification when something needs you."],
        ["Rules written as sentences", "“When the bay is above 30 °C for 10 s, turn the fan on.” Pick a recipe and adjust the numbers."],
        ["Simple view", "Just your areas, readings and on/off buttons, in everyday words."],
      ],
      metaDescription: "Dashboards, phone alerts and rules written as sentences, for the people who look after a greenhouse, a plant or a building.",
    },
    integrators: {
      eyebrow: "For integrators and installers",
      title: "You set it up. Your client just uses it.",
      points: [
        ["A workspace per client", "Kept apart, switched from one account."],
        ["Simple view and scenes", "Readings, switches and buttons in everyday words."],
        ["Remote support", "See what went wrong before you drive out."],
      ],
      metaDescription: "A workspace per client, Simple view and scene buttons for them, and remote support for you.",
    },
    developers: {
      eyebrow: "For developers",
      title: "A small, stable contract. Everything else is handled.",
      points: [
        ["One contract", "The same topics and payloads for our firmware and yours."],
        ["An API with keys", "Read devices and readings, manage rules, from your own software."],
        ["Webhooks", "Rule events delivered to your URL, retried when they fail."],
      ],
      metaDescription: "MQTT over TLS, small JSON payloads, a REST API with keys and webhooks: build devices and software on IO Driven.",
    },
  } satisfies Record<RoleSlug, Role>,
};

export type RolesCopy = typeof en;

const es: RolesCopy = {
  pointsLabel: "Qué obtienes",
  dayTitle: "Un día con IO Driven",
  day: [
    ["06:30", "Revisión de la mañana: las seis naves en rango en el dashboard."],
    ["13:48", "La nave 2 pasa de 30 °C y se queda ahí. El ventilador se enciende solo."],
    ["15:10", "Vuelve por debajo de 28 °C. Ventilador apagado. Ambos momentos quedan en el historial."],
    ["22:15", "Puerta de la cámara fría abierta 5 minutos. El turno de noche recibe un aviso push."],
    ["22:17", "Puerta cerrada. El aviso se resuelve solo."],
  ],
  projectTitle: "Cómo va un proyecto",
  project: [
    ["Crea el espacio de trabajo del cliente", "Invita al cliente como lector o admin."],
    ["Instala las placas", "Firmware desde el navegador; Wi-Fi desde el teléfono con un código QR."],
    ["Escribe las reglas y escenas", "Parte de recetas; cada regla trae las tres protecciones."],
    ["Entrega la vista simple", "Sin plantillas, topics ni credenciales en la pantalla del cliente."],
    ["Da soporte a distancia", "Salud, fallas e historial, desde tu propia cuenta."],
  ],
  integratorCardsTitle: "Hecho para tu forma de trabajar",
  integratorCards: [
    ["Un espacio de trabajo por cliente", "Los dispositivos, reglas y personas de cada cliente quedan separados. Cambia de cliente desde una sola cuenta."],
    ["Vista simple para clientes", "Tus clientes ven sus áreas, lecturas e interruptores con palabras de todos los días. Sin plantillas, sin topics, sin credenciales."],
    ["Botones de escena", "Convierte una regla en un botón, como “Iniciar riego” o “Modo noche”, que tus clientes pueden presionar en un dashboard o en la app."],
    ["Soporte a distancia", "La salud del dispositivo, los motivos de reinicio y los envíos fallidos te muestran qué salió mal antes de ir al sitio."],
    ["Sus equipos existentes", "Los dispositivos que pueden enviar nuestro JSON se suman hoy. Modbus y OPC UA con un pequeño conector edge en sitio están planeados."],
    ["Sus datos donde los necesitan", "Nube compartida para sitios pequeños, una instancia dedicada para una auditoría de seguridad, o en sitio. Los dispositivos se mudan sin cambiar el firmware."],
  ],
  devTitle: "Las piezas sobre las que construyes",
  devBlocks: [
    ["Contrato de dispositivo", "MQTT sobre TLS, una credencial por dispositivo, cada dispositivo limitado a sus propios topics.", "{tenant}/{device}/{metric}         telemetría\n{tenant}/{device}/cmd/{actuator}   comando (QoS 1)\n{tenant}/{device}/state/{actuator} estado deseado (retenido)\n{tenant}/{device}/ack/{actuator}   confirmación\n{tenant}/{device}/status           salud (retenido, Last Will)"],
    ["Payloads", "JSON pequeño. La marca de tiempo es opcional: si falta, el servidor pone la suya. Los comandos llevan vencimiento.", "→ {\"value\": 27.4, \"timestamp\": 1770001111}\n← {\"value\": true, \"issued_at\": 1770001111,\n   \"ttl\": 30, \"command_id\": \"uuid\"}"],
    ["API REST y webhooks", "API keys con alcance Lector o Admin y vencimiento. El webhook de una regla envía por POST el evento, el dispositivo y el valor a tu URL, con reintentos.", "GET  /devices\nPOST /rules\nAuthorization: Bearer iot_…"],
    ["Firmware listo", "Firmware precompilado para cinco familias de placas ESP32, instalado desde el navegador y configurado por cableado, no por código.", "ESP32 · ESP32-C3 · ESP32-S3\nESP32-C6 · ESP32-S2"],
  ],
  cta: {
    "site-teams": ["Crear un espacio", "Probar una regla primero"],
    integrators: ["Hablar con un especialista", "Ver las integraciones"],
    developers: ["Crear un espacio", "Ver dispositivos e integraciones"],
  },
  roles: {
    "site-teams": {
      eyebrow: "Para equipos de sitio",
      title: "Ve tu sitio de un vistazo. Deja que la rutina funcione sola.",
      points: [
        ["Dashboards y avisos al teléfono", "Cada lectura en una pantalla, y una notificación push cuando algo te necesita."],
        ["Reglas escritas como frases", "“Cuando la nave pase de 30 °C durante 10 s, enciende el ventilador.” Elige una receta y ajusta los números."],
        ["Vista simple", "Solo tus áreas, lecturas y botones de encendido, con palabras de todos los días."],
      ],
      metaDescription: "Dashboards, avisos al teléfono y reglas escritas como frases, para quienes cuidan un invernadero, una planta o un edificio.",
    },
    integrators: {
      eyebrow: "Para integradores e instaladores",
      title: "Tú lo configuras. Tu cliente solo lo usa.",
      points: [
        ["Un espacio por cliente", "Separados, y los cambias desde una sola cuenta."],
        ["Vista simple y escenas", "Lecturas, interruptores y botones con palabras de todos los días."],
        ["Soporte a distancia", "Mira qué salió mal antes de ir al sitio."],
      ],
      metaDescription: "Un espacio de trabajo por cliente, vista simple y botones de escena para ellos, y soporte a distancia para ti.",
    },
    developers: {
      eyebrow: "Para desarrolladores",
      title: "Un contrato pequeño y estable. Todo lo demás está resuelto.",
      points: [
        ["Un solo contrato", "Los mismos topics y payloads para nuestro firmware y el tuyo."],
        ["Una API con keys", "Lee dispositivos y lecturas, administra reglas, desde tu propio software."],
        ["Webhooks", "Los eventos de las reglas llegan a tu URL, con reintentos si fallan."],
      ],
      metaDescription: "MQTT sobre TLS, payloads JSON pequeños, una API REST con keys y webhooks: construye dispositivos y software sobre IO Driven.",
    },
  },
};

const COPY: Record<Locale, RolesCopy> = { en, es };

export function rolesCopy(locale: Locale): RolesCopy {
  return COPY[locale];
}
