/** The home page's copy (DESIGN.md §10). `es` is typed against `en`. */
import type { Locale } from "@iodriven/shared/i18n";

const en = {
  hero: {
    eyebrow: "Monitoring and automation for real equipment",
    line1: "Your sensors report.",
    line2: "Your rules decide.",
    line3: "Your equipment responds.",
    leadBefore: "IO Driven connects your sensors and machines, checks every reading ",
    leadBold: "the moment it arrives",
    leadAfter: ", and reacts in under two seconds: it turns on a fan, stops a pump or sends you an alert.",
    explore: "Explore the live demo",
    stats: [
      ["Reading to response", "< 2 s", "usually under half a second"],
      ["Devices on one server", "500–1,000", "no cluster to look after"],
      ["Sign-up to first reading", "10 min", "flash a board from the browser"],
      ["Where it runs", "Cloud or yours", "same devices, same app"],
    ] as [string, string, string][],
  },
  strip: {
    eyebrow: "Industries",
    title: "What do you run?",
    lead: "Anything that reports a number or a yes/no, and anything that can be switched. Pick the one closest to yours: each has its own page, with the rule running live.",
    link: "See it and try it →",
  },
  teaser: {
    eyebrow: "Try it · simulation",
    title: "Don't take our word for it. Drive a rule yourself.",
    lead: "Move the reading, change the thresholds, switch the safeguards. See what the equipment would do, and why. No account, no device.",
    open: "Open the live demo",
  },
  who: {
    eyebrow: "Who it's for",
    title: "One product, three reasons to use it.",
    link: "See what you get →",
  },
};

export type HomeCopy = typeof en;

const es: HomeCopy = {
  hero: {
    eyebrow: "Monitoreo y automatización para equipos reales",
    line1: "Tus sensores reportan.",
    line2: "Tus reglas deciden.",
    line3: "Tus equipos responden.",
    leadBefore: "IO Driven conecta tus sensores y máquinas, revisa cada lectura ",
    leadBold: "en cuanto llega",
    leadAfter: " y reacciona en menos de dos segundos: enciende un ventilador, detiene una bomba o te envía un aviso.",
    explore: "Explorar la demo en vivo",
    stats: [
      ["De la lectura a la respuesta", "< 2 s", "normalmente menos de medio segundo"],
      ["Dispositivos en un servidor", "500–1,000", "sin clúster que cuidar"],
      ["Del registro a la primera lectura", "10 min", "instala el firmware desde el navegador"],
      ["Dónde corre", "Nube o la tuya", "mismos dispositivos, misma app"],
    ],
  },
  strip: {
    eyebrow: "Sectores",
    title: "¿Qué tienes funcionando?",
    lead: "Cualquier cosa que reporte un número o un sí/no, y cualquier cosa que se pueda accionar. Elige la más parecida a la tuya: cada una tiene su página, con la regla funcionando en vivo.",
    link: "Verlo y probarlo →",
  },
  teaser: {
    eyebrow: "Pruébalo · simulación",
    title: "No nos creas: maneja una regla tú mismo.",
    lead: "Mueve la lectura, cambia los umbrales, apaga y enciende las protecciones. Mira qué haría el equipo, y por qué. Sin cuenta, sin dispositivo.",
    open: "Abrir la demo en vivo",
  },
  who: {
    eyebrow: "Para quién es",
    title: "Un producto, tres razones para usarlo.",
    link: "Ver qué obtienes →",
  },
};

const COPY: Record<Locale, HomeCopy> = { en, es };

export function homeCopy(locale: Locale): HomeCopy {
  return COPY[locale];
}
