/**
 * The industries' copy (DESIGN.md §10): the overview, each industry page,
 * and the example rule the home page shows. "What you need" statuses follow
 * docs/SCOPE.md: native = Works today, contract = Your firmware, planned =
 * Planned. Nothing planned is described as available. `es` is typed
 * against `en`.
 */
import type { Locale } from "@iodriven/shared/i18n";
import type { IndustrySlug } from "./common";
import type { ScenarioKey } from "../rule-sim";

export type Status = "native" | "contract" | "planned";
export type NeedGroup = [title: string, items: [name: string, status: Status, detail: string][]];

type Industry = {
  problem: string;
  solution: string;
  benefit: string;
  rule: string;
  needs: NeedGroup[];
  faq: [string, string][];
};

/** The simulation each industry runs (rule-sim.ts). */
export const INDUSTRY_SCENARIO: Record<IndustrySlug, ScenarioKey> = { greenhouses: "greenhouse", tanks: "tank", "cold-rooms": "coldroom", machines: "line" };

const en = {
  overview: {
    eyebrow: "Industries",
    title: "Real sites, the same three steps.",
    lead: "Every setup is a sensor, a rule in plain words and something that responds. Pick yours to see what it measures, what it switches and a typical rule, running.",
    cardLink: "See it, and try the rule →",
    metaTitle: "Industries · IO Driven",
  },
  page: {
    crumbs: "Industries",
    problem: "The problem",
    solution: "What IO Driven does",
    benefit: "What you get",
    simEyebrow: "See it work · simulation",
    simTitle: "A typical rule, running.",
    tryFull: "Open it full size on Try it",
    needsEyebrow: "What you need",
    needsTitle: "Parts for a setup like this",
    needsFoot: ["Not sure what fits?", "See all devices", "or", "ask us"] as [string, string, string, string],
    faqEyebrow: "Questions",
    faqTitle: (title: string) => `What people ask about ${title.toLowerCase()}`,
    others: "Other industries",
    talk: "Talk to us about it",
  },
  status: { native: "Works today", contract: "Your firmware", planned: "Planned" } satisfies Record<Status, string>,
  items: {
    greenhouses: {
      problem: "Temperature and humidity swing through the day, and a fan left on a timer is either too late or too early.",
      solution: "Fans, vents, misting and irrigation follow the readings, bay by bay.",
      benefit: "Less walking the rows to check, and the same response at 3 a.m. as at noon.",
      rule: "When temperature is above 30 °C for 10 s, turn the fan on. Turn it off below 28 °C.",
      needs: [
        ["Sensors", [["ESP32 board", "native", "Installed from the browser; Wi-Fi set up from a phone"], ["DHT22 air temperature and humidity", "native", "One per bay"], ["Soil moisture probe", "native", "Any 0–3.3 V analog sensor"]]],
        ["Outputs", [["Relay for each fan, vent motor or valve", "native", "Use a contactor rated for the motor"]]],
        ["Already have a climate controller?", [["Read it through Modbus", "planned", "With an edge connector on your network"]]],
      ],
      faq: [
        ["Can each bay have its own rules?", "Yes. Each bay's sensor is its own device, and each rule names the sensors it watches and the outputs it switches."],
        ["What happens if a sensor stops reporting?", "Missing or stale readings count as unknown, never as normal: the rule doesn't switch anything on a guess, and the device shows as offline."],
        ["Can I still switch the fan by hand?", "Yes, from the web or the Android app. Put the output in manual mode and the rule only alerts you instead of switching."],
      ],
    },
    tanks: {
      problem: "A pump that runs dry burns out; a tank that overflows wastes water and floods the room.",
      solution: "Level, pressure and flow are watched continuously; pumps stop and alerts go out when a limit is reached.",
      benefit: "Problems are caught before they damage equipment, with the history to show what happened.",
      rule: "When the tank is below 20 %, stop the pump. Start it again once it's back above 30 %.",
      needs: [
        ["Sensors", [["ESP32 board", "native", "Installed from the browser; Wi-Fi set up from a phone"], ["HC-SR04 ultrasonic level sensor", "native", "Mounted above the water"], ["Pressure transmitter", "native", "Any 0–3.3 V analog sensor"], ["Flow meter with pulse output", "native", "Read by the pulse counter"]]],
        ["Outputs", [["Relay driving the pump contactor", "native", "Never switch a motor directly from the board"]]],
        ["Already have a PLC?", [["Read it through Modbus", "planned", "With an edge connector on your network"], ["Send its readings over HTTP", "contract", "If the PLC or gateway can post JSON"]]],
      ],
      faq: [
        ["Does it replace the float switch or dry-run protection?", "No. Keep the protection that's built into the pump panel. IO Driven adds monitoring, history, alerts and a second line of control on top of it."],
        ["What if the board is offline when the level drops?", "No command can reach an offline board. When it reconnects it immediately gets the latest intended state, and commands expire, so it never acts on an old instruction."],
        ["Can one rule watch several tanks?", "Yes. A rule can combine readings from more than one device, for example: stop the pump if either tank is below 20 %."],
      ],
    },
    "cold-rooms": {
      problem: "A door left open or a compressor that stops can spoil a room's stock overnight.",
      solution: "Temperature and door state are watched; the right people are alerted on their phones.",
      benefit: "You hear about it in minutes, with a temperature record for every hour.",
      rule: "When the room is warmer than −15 °C for 2 min, sound the alarm and alert the shift.",
      needs: [
        ["Sensors", [["ESP32 board", "native", "Installed from the browser; Wi-Fi set up from a phone"], ["DS18B20 temperature probes", "native", "Up to four on one cable, one board"], ["Door contact", "native", "A magnetic switch on a digital input"]]],
        ["Outputs and alerts", [["Relay for a siren or light", "native", ""], ["Email and Android push alerts", "native", "Critical alerts can reach the phone"], ["Webhook to your own system", "native", "Signed, for an SMS service or a ticketing tool"]]],
      ],
      faq: [
        ["Can it send text messages?", "Not directly. Email and Android push work today; a webhook can hand the alert to an SMS service you already use."],
        ["Will I have a temperature record for inspections?", "Yes. Every reading is kept and charted for as long as your plan's history lasts, with hourly summaries for the long view."],
        ["Who gets the alert?", "The people you choose for that rule. Each person decides whether their phone gets critical alerts only, or warnings too."],
      ],
    },
    machines: {
      problem: "Machine conditions live on separate panels, and nobody sees a drift until something breaks.",
      solution: "Vibration, current, counts and run state from supported sensors land in one place.",
      benefit: "Maintenance sees trends early and gets an email the moment a limit is crossed.",
      rule: "When vibration stays above 1.5 g for 10 s, stop the line and email maintenance. A person restarts it after checking.",
      needs: [
        ["Sensors", [["ESP32 board", "native", "Installed from the browser; Wi-Fi set up from a phone"], ["MPU6050 vibration sensor", "native", "Mounted on the motor or bearing housing"], ["Clamp-on current sensor", "native", "With a 0–3.3 V analog output"], ["Part counter", "native", "A proximity or photo sensor on the pulse counter"], ["Run state", "native", "A spare contact on a digital input"]]],
        ["Outputs", [["Relay into the line's stop circuit", "native", "Wired by an electrician, alongside the emergency stop, never in its place"], ["Stack light", "native", "One relay per colour"]]],
        ["Already have a PLC?", [["Read it through Modbus", "planned", "With an edge connector on your network"], ["Read it through OPC UA", "planned", "The connector stays on your network"]]],
      ],
      faq: [
        ["Can it replace the emergency stop?", "No. Emergency stops and safety relays stay exactly as they are. IO Driven is monitoring and automation, not a certified safety system."],
        ["Will the line restart by itself?", "Not with this rule. Stopping is automatic; restarting is a person's decision after checking the machine, from the web or the Android app."],
        ["Is an MPU6050 enough for vibration?", "It's good at catching a rising vibration level, the “something changed” signal. It doesn't replace a dedicated vibration-analysis system."],
      ],
    },
  } satisfies Record<IndustrySlug, Industry>,
};

export type IndustriesCopy = typeof en;

const es: IndustriesCopy = {
  overview: {
    eyebrow: "Sectores",
    title: "Sitios reales, los mismos tres pasos.",
    lead: "Cada instalación es un sensor, una regla en palabras sencillas y algo que responde. Elige la tuya para ver qué mide, qué acciona y una regla típica, funcionando.",
    cardLink: "Verlo y probar la regla →",
    metaTitle: "Sectores · IO Driven",
  },
  page: {
    crumbs: "Sectores",
    problem: "El problema",
    solution: "Qué hace IO Driven",
    benefit: "Qué ganas",
    simEyebrow: "Míralo funcionar · simulación",
    simTitle: "Una regla típica, funcionando.",
    tryFull: "Ábrela en grande en Pruébalo",
    needsEyebrow: "Qué necesitas",
    needsTitle: "Piezas para una instalación así",
    needsFoot: ["¿No sabes qué te sirve?", "Mira todos los dispositivos", "o", "pregúntanos"],
    faqEyebrow: "Preguntas",
    faqTitle: (title) => `Lo que preguntan sobre ${title.toLowerCase()}`,
    others: "Otros sectores",
    talk: "Hablemos de tu caso",
  },
  status: { native: "Funciona hoy", contract: "Tu firmware", planned: "Planeado" },
  items: {
    greenhouses: {
      problem: "La temperatura y la humedad cambian durante el día, y un ventilador con temporizador llega o muy tarde o muy temprano.",
      solution: "Ventiladores, ventanas, nebulización y riego siguen las lecturas, nave por nave.",
      benefit: "Menos recorridos para revisar, y la misma respuesta a las 3 a. m. que al mediodía.",
      rule: "Cuando la temperatura esté por encima de 30 °C durante 10 s, enciende el ventilador. Apágalo por debajo de 28 °C.",
      needs: [
        ["Sensores", [["Placa ESP32", "native", "Se instala desde el navegador; el Wi-Fi se configura desde el teléfono"], ["DHT22 de temperatura y humedad del aire", "native", "Uno por nave"], ["Sonda de humedad del suelo", "native", "Cualquier sensor analógico de 0–3,3 V"]]],
        ["Salidas", [["Relé para cada ventilador, motor de ventana o válvula", "native", "Usa un contactor dimensionado para el motor"]]],
        ["¿Ya tienes un controlador de clima?", [["Leerlo por Modbus", "planned", "Con un conector edge en tu red"]]],
      ],
      faq: [
        ["¿Cada nave puede tener sus propias reglas?", "Sí. El sensor de cada nave es su propio dispositivo, y cada regla indica qué sensores vigila y qué salidas acciona."],
        ["¿Qué pasa si un sensor deja de reportar?", "Una lectura que falta o que está vieja cuenta como desconocida, nunca como normal: la regla no acciona nada a ciegas y el dispositivo aparece sin conexión."],
        ["¿Puedo seguir accionando el ventilador a mano?", "Sí, desde la web o la app de Android. Pon la salida en modo manual y la regla solo te avisa en lugar de accionar."],
      ],
    },
    tanks: {
      problem: "Una bomba que trabaja en seco se quema; un tanque que rebalsa desperdicia agua e inunda la sala.",
      solution: "Nivel, presión y caudal se vigilan sin parar; las bombas se detienen y salen avisos cuando se llega a un límite.",
      benefit: "Los problemas se detectan antes de dañar el equipo, con el historial para mostrar qué pasó.",
      rule: "Cuando el tanque esté por debajo de 20 %, detén la bomba. Vuelve a encenderla cuando pase de 30 %.",
      needs: [
        ["Sensores", [["Placa ESP32", "native", "Se instala desde el navegador; el Wi-Fi se configura desde el teléfono"], ["Sensor de nivel ultrasónico HC-SR04", "native", "Montado sobre el agua"], ["Transmisor de presión", "native", "Cualquier sensor analógico de 0–3,3 V"], ["Caudalímetro con salida de pulsos", "native", "Lo lee el contador de pulsos"]]],
        ["Salidas", [["Relé que maneja el contactor de la bomba", "native", "Nunca accionar un motor directo desde la placa"]]],
        ["¿Ya tienes un PLC?", [["Leerlo por Modbus", "planned", "Con un conector edge en tu red"], ["Enviar sus lecturas por HTTP", "contract", "Si el PLC o el gateway puede enviar JSON"]]],
      ],
      faq: [
        ["¿Reemplaza al flotador o a la protección contra trabajo en seco?", "No. Mantén la protección del tablero de la bomba. IO Driven agrega monitoreo, historial, avisos y una segunda línea de control encima."],
        ["¿Y si la placa está sin conexión cuando baja el nivel?", "Ningún comando puede llegar a una placa sin conexión. Al reconectarse recibe de inmediato el último estado previsto, y los comandos expiran, así nunca actúa con una orden vieja."],
        ["¿Una regla puede vigilar varios tanques?", "Sí. Una regla puede combinar lecturas de más de un dispositivo, por ejemplo: detén la bomba si cualquiera de los dos tanques está por debajo de 20 %."],
      ],
    },
    "cold-rooms": {
      problem: "Una puerta que queda abierta o un compresor que se detiene puede echar a perder la mercadería en una noche.",
      solution: "Se vigilan la temperatura y la puerta; las personas indicadas reciben el aviso en su teléfono.",
      benefit: "Te enteras en minutos, con un registro de temperatura de cada hora.",
      rule: "Cuando la cámara esté por encima de −15 °C durante 2 min, haz sonar la alarma y avisa al turno.",
      needs: [
        ["Sensores", [["Placa ESP32", "native", "Se instala desde el navegador; el Wi-Fi se configura desde el teléfono"], ["Sondas de temperatura DS18B20", "native", "Hasta cuatro en un cable, una placa"], ["Contacto de puerta", "native", "Un interruptor magnético en una entrada digital"]]],
        ["Salidas y avisos", [["Relé para una sirena o una luz", "native", ""], ["Avisos por correo y push en Android", "native", "Los avisos críticos pueden llegar al teléfono"], ["Webhook a tu propio sistema", "native", "Firmado, para un servicio de SMS o de tickets"]]],
      ],
      faq: [
        ["¿Puede enviar mensajes de texto?", "No directamente. El correo y los push en Android funcionan hoy; un webhook puede pasarle el aviso a un servicio de SMS que ya uses."],
        ["¿Tendré un registro de temperatura para las inspecciones?", "Sí. Cada lectura se guarda y se grafica durante todo el historial de tu plan, con resúmenes por hora para el largo plazo."],
        ["¿Quién recibe el aviso?", "Las personas que elijas para esa regla. Cada una decide si su teléfono recibe solo los avisos críticos o también las advertencias."],
      ],
    },
    machines: {
      problem: "El estado de las máquinas está en paneles separados, y nadie ve una desviación hasta que algo se rompe.",
      solution: "Vibración, corriente, conteos y estado de marcha de sensores compatibles llegan a un solo lugar.",
      benefit: "Mantenimiento ve las tendencias a tiempo y recibe un correo en cuanto se pasa un límite.",
      rule: "Cuando la vibración se mantenga por encima de 1,5 g durante 10 s, detén la línea y avisa a mantenimiento por correo. Una persona la vuelve a arrancar después de revisar.",
      needs: [
        ["Sensores", [["Placa ESP32", "native", "Se instala desde el navegador; el Wi-Fi se configura desde el teléfono"], ["Sensor de vibración MPU6050", "native", "Montado en el motor o en la caja del rodamiento"], ["Sensor de corriente de pinza", "native", "Con salida analógica de 0–3,3 V"], ["Contador de piezas", "native", "Un sensor de proximidad o fotoeléctrico en el contador de pulsos"], ["Estado de marcha", "native", "Un contacto libre en una entrada digital"]]],
        ["Salidas", [["Relé en el circuito de paro de la línea", "native", "Cableado por un electricista, junto a la parada de emergencia, nunca en su lugar"], ["Baliza", "native", "Un relé por color"]]],
        ["¿Ya tienes un PLC?", [["Leerlo por Modbus", "planned", "Con un conector edge en tu red"], ["Leerlo por OPC UA", "planned", "El conector se queda en tu red"]]],
      ],
      faq: [
        ["¿Puede reemplazar la parada de emergencia?", "No. Las paradas de emergencia y los relés de seguridad quedan exactamente como están. IO Driven es monitoreo y automatización, no un sistema de seguridad certificado."],
        ["¿La línea vuelve a arrancar sola?", "No con esta regla. Detenerla es automático; volver a arrancarla es decisión de una persona después de revisar la máquina, desde la web o la app de Android."],
        ["¿Alcanza un MPU6050 para medir vibración?", "Sirve para detectar que el nivel de vibración sube, la señal de “algo cambió”. No reemplaza un sistema dedicado de análisis de vibraciones."],
      ],
    },
  },
};

const COPY: Record<Locale, IndustriesCopy> = { en, es };

export function industriesCopy(locale: Locale): IndustriesCopy {
  return COPY[locale];
}
