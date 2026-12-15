/** The /try page's copy (DESIGN.md §10). `es` is typed against `en`. */
import type { Locale } from "@iodriven/shared/i18n";

const en = {
  eyebrow: "Try it · simulation",
  title: "Drive a rule yourself.",
  lead: "Pick a situation, move the reading, change the rule and watch what the equipment would do, and why. No account, no device.",
  metaTitle: "Try a rule · IO Driven",
  metaDescription: "A simulation in your browser: a greenhouse fan, a tank and pump, a cold room alarm and a machine line stop, with hold time, hysteresis and a minimum interval.",
};

export type TryCopy = typeof en;

const es: TryCopy = {
  eyebrow: "Pruébalo · simulación",
  title: "Maneja una regla tú mismo.",
  lead: "Elige una situación, mueve la lectura, cambia la regla y mira qué haría el equipo, y por qué. Sin cuenta, sin dispositivo.",
  metaTitle: "Prueba una regla · IO Driven",
  metaDescription: "Una simulación en tu navegador: un ventilador de invernadero, un tanque con bomba, una alarma de cámara fría y un paro de línea, con tiempo de espera, histéresis e intervalo mínimo.",
};

const COPY: Record<Locale, TryCopy> = { en, es };

export function tryCopy(locale: Locale): TryCopy {
  return COPY[locale];
}
