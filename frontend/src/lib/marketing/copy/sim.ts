/**
 * The rule simulation's words (rule-sim.ts, DESIGN.md §10), in each
 * language. Status words follow §3 (Armed · Holding · Waiting · Fired ·
 * Unknown). `es` is typed against `en`.
 */
import type { Locale } from "@iodriven/shared/i18n";
import type { LogEntry, ScenarioKey, Why } from "../rule-sim";

type Words = {
  /** The scenario tab. */
  title: string;
  metric: string;
  out: string;
  /** The output's state: [when false, when true]. */
  state: [string, string];
  /** "turn the fan on" — what the rule does when it fires. */
  act: string;
  /** "turn it off" — what re-arming does (absent when nothing runs on re-arm). */
  clear?: string;
  /** The hand switch: [to set false, to set true]. */
  toggle: [string, string];
  event: [string, string];
  notify?: string;
};

type Fmt = (v: number) => string;
type Dir = "above" | "below";

type StatusWords = {
  unknown: [string, string];
  fired: [string, (dir: Dir, reset: string) => string];
  waiting: [string, (left: number) => string];
  holding: [string, (held: number, hold: number) => string];
  armed: [string, (dir: Dir, on: string) => string];
};

const en = {
  banner: ["Simulation.", "This runs in your browser. Nothing here is connected to a real device."] as [string, string],
  tabs: "Situation",
  rule: "Rule",
  reporting: "Reporting every second",
  noReading: "No reading",
  chart: "The reading over the last minute and a half, with the rule's levels",
  onLine: (dir: "above" | "below"): string => (dir === "above" ? "on" : "acts"),
  resetLine: "resets",
  history: "History",
  reading: "The reading",
  letItRun: "Let it run",
  setIt: "Set it yourself",
  quiet: "Sensor goes quiet",
  reports: "Sensor reports again",
  theRule: "The rule",
  turnsOn: "Turns on at",
  resets: "Resets at",
  hold: "Hold time",
  interval: "Minimum interval",
  automatic: "Automatic",
  manual: "Manual",
  manualSuffix: "manual",
  pause: "Pause",
  resume: "Resume",
  restart: "Start over",
  seconds: (n: number) => `${n} s`,
  status: {
    unknown: ["Unknown", "No reading: nothing switches"],
    fired: ["Fired", (dir, reset) => `resets ${dir === "above" ? "below" : "above"} ${reset}`],
    waiting: ["Waiting", (left) => `minimum interval: ${left} s left`],
    holding: ["Holding", (held, hold) => `${held} of ${hold} s`],
    armed: ["Armed", (dir, on) => `watching for ${dir} ${on}`],
  } as StatusWords,
  scenarios: {
    greenhouse: {
      title: "Greenhouse fan", metric: "Temperature", out: "Fan", state: ["Off", "On"], act: "turn the fan on", clear: "turn it off",
      toggle: ["Turn the fan off", "Turn the fan on"], event: ["Sunny spell", "The sun comes out: the bay heats up fast."],
    },
    tank: {
      title: "Tank and pump", metric: "Tank level", out: "Pump", state: ["Off", "On"], act: "stop the pump", clear: "start it again",
      toggle: ["Stop the pump", "Start the pump"], event: ["Big draw", "Someone opens every tap downstream: the level drops."],
    },
    coldroom: {
      title: "Cold room alarm", metric: "Room temperature", out: "Alarm", state: ["Quiet", "Sounding"], act: "sound the alarm and alert the shift", clear: "silence it",
      toggle: ["Silence the alarm", "Sound the alarm"], event: ["Door left open", "A pallet goes in and the door stays open for a while."],
      notify: "Push alert to the shift: cold room 1 is warm.",
    },
    line: {
      title: "Machine line stop", metric: "Vibration", out: "Line", state: ["Stopped", "Running"], act: "stop the line and email maintenance",
      toggle: ["Stop the line", "Restart the line"], event: ["Bearing wears", "A bearing starts to fail: vibration climbs."],
      notify: "Email to maintenance: vibration on line 2.",
    },
  } satisfies Record<ScenarioKey, Words>,
  sentence: (w: Words, dir: "above" | "below", on: string, hold: number, reset: string) =>
    `When ${w.metric.toLowerCase()} is ${dir} ${on} for ${hold} s, ${w.act}. ` +
    (w.clear ? `${cap(w.clear)} ${dir === "above" ? "below" : "above"} ${reset}.` : `It re-arms ${dir === "above" ? "below" : "above"} ${reset}; a person restarts it.`),
  log: (e: LogEntry, w: Words, dir: "above" | "below", fmt: Fmt, on: string): string => {
    switch (e.code) {
      case "started": return `Simulation started. ${w.out} is ${w.state[+!!e.out].toLowerCase()}.`;
      case "holding": return `${w.metric} ${fmt(e.value!)}: ${dir} ${on}. Holding ${e.n} s.`;
      case "spike": return `Dropped back after ${e.n} s. Brief spike ignored.`;
      case "waiting": return `Minimum interval: the rule acted ${e.n} s ago, so it waits ${e.m} s more.`;
      case "fired": return `Rule fired: ${w.metric.toLowerCase()} stayed ${dir} ${on} for ${e.n} s.`;
      case "manualWould": return `Manual mode: the rule would ${w.act}, so it only alerts you.`;
      case "notify": return w.notify ?? "Alert sent.";
      case "rearmed": return "Back past the reset level: rule re-armed.";
      case "staysOff": return `${w.out} stays ${w.state[0].toLowerCase()}: it never restarts by itself.`;
      case "switched": return `${w.out} → ${w.state[+!!e.out].toUpperCase()} (${e.by === "rule" ? "rule" : e.by === "cleared" ? "rule re-armed" : "by hand"})`;
      case "confirmed": return `${w.out} confirmed ${w.state[+!!e.out].toLowerCase()}.`;
      case "event": return w.event[1];
      case "quiet": return "Sensor stopped reporting. Reading unknown: nothing switches.";
      case "reporting": return "Sensor is reporting again.";
      case "manual": return `Manual mode: you control the ${w.out.toLowerCase()}; the rule only alerts.`;
      case "auto": return `Automatic mode: the rule controls the ${w.out.toLowerCase()}.`;
    }
  },
  why: (k: Why, a: { w: Words; dir: "above" | "below"; on: string; reset: string; now: string; hold: number; out: boolean; ago: number }): string => {
    const o = a.w.out.toLowerCase(), state = a.w.state[+a.out].toLowerCase(), back = a.dir === "above" ? "below" : "above";
    switch (k) {
      case "unknown": return `The sensor stopped reporting. IO Driven treats that as unknown, not as “all clear”: the ${o} stays ${state} and the rule neither fires nor resets until readings return.`;
      case "manualFired": return `The rule fired, but you're in manual mode: it alerts instead of switching. You decide when the ${o} changes.`;
      case "firedStays": return `The ${o} is ${state} because ${a.w.metric.toLowerCase()} stayed ${a.dir} ${a.on} for ${a.hold} s, and maintenance was emailed. It won't restart by itself: the rule re-arms once it's ${back} ${a.reset} (now ${a.now}), and a person restarts the ${o} after checking it.`;
      case "stoppedRearmed": return `The ${o} is ${state} and the rule has re-armed. A stopped ${o} never restarts by itself: use “${a.w.toggle[1]}” once it's been checked.`;
      case "fired": return `The ${o} is ${state} because ${a.w.metric.toLowerCase()} stayed ${a.dir} ${a.on} for ${a.hold} s. It will ${a.w.clear} once it's ${back} ${a.reset} (now ${a.now}). The gap stops it flicking on and off.`;
      case "waiting": return `The condition is met, but the rule acted only ${a.ago} s ago. The minimum interval makes it wait, whatever the data does.`;
      case "holding": return `${a.w.metric} is ${a.dir} ${a.on}. The rule is holding: it acts only if this lasts ${a.hold} s, so a brief spike is ignored.`;
      case "inRange": return `Everything is in range. The rule will ${a.w.act} if ${a.w.metric.toLowerCase()} goes ${a.dir} ${a.on} for ${a.hold} s.`;
    }
  },
};

function cap(s: string) {
  return s[0].toUpperCase() + s.slice(1);
}

export type SimCopy = typeof en;

const es: SimCopy = {
  banner: ["Simulación.", "Corre en tu navegador. Nada aquí está conectado a un dispositivo real."],
  tabs: "Situación",
  rule: "Regla",
  reporting: "Reporta cada segundo",
  noReading: "Sin lectura",
  chart: "La lectura del último minuto y medio, con los niveles de la regla",
  onLine: (dir) => (dir === "above" ? "enciende" : "actúa"),
  resetLine: "rearma",
  history: "Historial",
  reading: "La lectura",
  letItRun: "Dejar que corra",
  setIt: "Fijarla tú",
  quiet: "El sensor deja de reportar",
  reports: "El sensor vuelve a reportar",
  theRule: "La regla",
  turnsOn: "Actúa en",
  resets: "Se rearma en",
  hold: "Tiempo de permanencia",
  interval: "Intervalo mínimo",
  automatic: "Automático",
  manual: "Manual",
  manualSuffix: "manual",
  pause: "Pausar",
  resume: "Seguir",
  restart: "Empezar de nuevo",
  seconds: (n) => `${n} s`,
  status: {
    unknown: ["Desconocido", "Sin lectura: nada se acciona"],
    fired: ["Disparada", (dir, reset) => `se rearma ${dir === "above" ? "por debajo de" : "por encima de"} ${reset}`],
    waiting: ["Esperando", (left) => `intervalo mínimo: faltan ${left} s`],
    holding: ["En permanencia", (held, hold) => `${held} de ${hold} s`],
    armed: ["Armada", (dir, on) => `vigila ${dir === "above" ? "por encima de" : "por debajo de"} ${on}`],
  },
  scenarios: {
    greenhouse: {
      title: "Ventilador de invernadero", metric: "Temperatura", out: "Ventilador", state: ["Apagado", "Encendido"], act: "encender el ventilador", clear: "apagarlo",
      toggle: ["Apagar el ventilador", "Encender el ventilador"], event: ["Rato de sol", "Sale el sol: la nave se calienta rápido."],
    },
    tank: {
      title: "Tanque y bomba", metric: "Nivel del tanque", out: "Bomba", state: ["Apagada", "Encendida"], act: "detener la bomba", clear: "volver a encenderla",
      toggle: ["Detener la bomba", "Encender la bomba"], event: ["Gran consumo", "Alguien abre todas las llaves aguas abajo: el nivel baja."],
    },
    coldroom: {
      title: "Alarma de cámara fría", metric: "Temperatura de la cámara", out: "Alarma", state: ["En silencio", "Sonando"], act: "hacer sonar la alarma y avisar al turno", clear: "silenciarla",
      toggle: ["Silenciar la alarma", "Hacer sonar la alarma"], event: ["Puerta abierta", "Entra un pallet y la puerta queda abierta un rato."],
      notify: "Aviso push al turno: la cámara fría 1 está tibia.",
    },
    line: {
      title: "Paro de línea", metric: "Vibración", out: "Línea", state: ["Detenida", "En marcha"], act: "detener la línea y avisar por correo a mantenimiento",
      toggle: ["Detener la línea", "Volver a arrancar la línea"], event: ["Rodamiento gastado", "Un rodamiento empieza a fallar: la vibración sube."],
      notify: "Correo a mantenimiento: vibración en la línea 2.",
    },
  },
  sentence: (w, dir, on, hold, reset) =>
    `Cuando ${w.metric.toLowerCase()} esté ${dir === "above" ? "por encima de" : "por debajo de"} ${on} durante ${hold} s, ${w.act}. ` +
    (w.clear ? `${cap(w.clear)} ${dir === "above" ? "por debajo de" : "por encima de"} ${reset}.` : `Se rearma ${dir === "above" ? "por debajo de" : "por encima de"} ${reset}; una persona la vuelve a arrancar.`),
  log: (e, w, dir, fmt, on) => {
    const side = dir === "above" ? "por encima de" : "por debajo de";
    switch (e.code) {
      case "started": return `Simulación iniciada. ${w.out}: ${w.state[+!!e.out].toLowerCase()}.`;
      case "holding": return `${w.metric} ${fmt(e.value!)}: ${side} ${on}. Permanencia de ${e.n} s.`;
      case "spike": return `Volvió después de ${e.n} s. Pico breve ignorado.`;
      case "waiting": return `Intervalo mínimo: la regla actuó hace ${e.n} s, así que espera ${e.m} s más.`;
      case "fired": return `Regla disparada: ${w.metric.toLowerCase()} se mantuvo ${side} ${on} durante ${e.n} s.`;
      case "manualWould": return `Modo manual: la regla iría a ${w.act}, así que solo te avisa.`;
      case "notify": return w.notify ?? "Aviso enviado.";
      case "rearmed": return "Pasó el nivel de rearme: regla rearmada.";
      case "staysOff": return `${w.out}: sigue ${w.state[0].toLowerCase()}; nunca vuelve a arrancar sola.`;
      case "switched": return `${w.out} → ${w.state[+!!e.out].toUpperCase()} (${e.by === "rule" ? "regla" : e.by === "cleared" ? "regla rearmada" : "a mano"})`;
      case "confirmed": return `${w.out}: confirmado ${w.state[+!!e.out].toLowerCase()}.`;
      case "event": return w.event[1];
      case "quiet": return "El sensor dejó de reportar. Lectura desconocida: nada se acciona.";
      case "reporting": return "El sensor vuelve a reportar.";
      case "manual": return `Modo manual: tú controlas ${w.out.toLowerCase()}; la regla solo avisa.`;
      case "auto": return `Modo automático: la regla controla ${w.out.toLowerCase()}.`;
    }
  },
  why: (k, a) => {
    const o = a.w.out.toLowerCase(), state = a.w.state[+a.out].toLowerCase();
    const side = a.dir === "above" ? "por encima de" : "por debajo de", back = a.dir === "above" ? "por debajo de" : "por encima de";
    switch (k) {
      case "unknown": return `El sensor dejó de reportar. IO Driven lo trata como desconocido, no como “todo bien”: ${o} sigue ${state} y la regla no se dispara ni se rearma hasta que vuelvan las lecturas.`;
      case "manualFired": return `La regla se disparó, pero estás en modo manual: avisa en lugar de accionar. Tú decides cuándo cambia ${o}.`;
      case "firedStays": return `${cap(o)}: ${state}, porque ${a.w.metric.toLowerCase()} se mantuvo ${side} ${a.on} durante ${a.hold} s, y se avisó a mantenimiento por correo. No vuelve a arrancar sola: la regla se rearma cuando esté ${back} ${a.reset} (ahora ${a.now}), y una persona la arranca después de revisarla.`;
      case "stoppedRearmed": return `${cap(o)}: ${state}, y la regla ya se rearmó. Una ${o} detenida nunca arranca sola: usa “${a.w.toggle[1]}” cuando la hayan revisado.`;
      case "fired": return `${cap(o)}: ${state}, porque ${a.w.metric.toLowerCase()} se mantuvo ${side} ${a.on} durante ${a.hold} s. Va a ${a.w.clear} cuando esté ${back} ${a.reset} (ahora ${a.now}). Esa diferencia evita que se encienda y apague sin parar.`;
      case "waiting": return `La condición se cumple, pero la regla actuó hace solo ${a.ago} s. El intervalo mínimo la hace esperar, digan lo que digan los datos.`;
      case "holding": return `${a.w.metric} está ${side} ${a.on}. La regla está en permanencia: solo actúa si esto dura ${a.hold} s, así un pico breve se ignora.`;
      case "inRange": return `Todo está en rango. La regla va a ${a.w.act} si ${a.w.metric.toLowerCase()} pasa ${side} ${a.on} durante ${a.hold} s.`;
    }
  },
};

const COPY: Record<Locale, SimCopy> = { en, es };

export function simCopy(locale: Locale): SimCopy {
  return COPY[locale];
}
