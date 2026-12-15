/**
 * The public site's shared copy (DESIGN.md §10): header, menus, the close
 * band, footer and photo credits, in each language. Each page has its own
 * module next to this one. `es` is typed against `en`, so a missing or
 * extra entry fails `tsc`.
 */
import type { Locale } from "@iodriven/shared/i18n";
import type { PhotoKey } from "../photos";

export type IndustrySlug = "greenhouses" | "tanks" | "cold-rooms" | "machines";
export type RoleSlug = "site-teams" | "integrators" | "developers";

export const INDUSTRY_SLUGS: IndustrySlug[] = ["greenhouses", "tanks", "cold-rooms", "machines"];
export const ROLE_SLUGS: RoleSlug[] = ["site-teams", "integrators", "developers"];

export const INDUSTRY_PHOTOS: Record<IndustrySlug, PhotoKey> = {
  greenhouses: "greenhouse-wide",
  tanks: "pumps",
  "cold-rooms": "cold-room-inside",
  machines: "machines",
};
export const ROLE_PHOTOS: Record<RoleSlug, PhotoKey> = { "site-teams": "greenhouse", integrators: "installer", developers: "developer" };

const en = {
  nav: {
    label: "Site",
    industries: "Industries",
    allIndustries: "All industries",
    how: "How it works",
    who: "Who it's for",
    devices: "Devices",
    deployment: "Deployment",
    try: "Try it live",
    menu: "Menu",
    more: "More",
    talk: "Talk to us",
    createWorkspace: "Create a workspace",
    signIn: "Sign in",
    openConsole: "Open console",
    skip: "Skip to content",
  },
  /** Industry names and a short "what it watches" line, for menus and cards. */
  industries: {
    greenhouses: { tag: "Agriculture", title: "Greenhouses", watches: "Air temperature, humidity" },
    tanks: { tag: "Water", title: "Tanks and pumps", watches: "Water level, pressure" },
    "cold-rooms": { tag: "Food", title: "Cold rooms", watches: "Temperature, door contact" },
    machines: { tag: "Industry", title: "Machines and lines", watches: "Vibration, current" },
  } satisfies Record<IndustrySlug, { tag: string; title: string; watches: string }>,
  roles: {
    "site-teams": {
      short: "Site teams",
      nav: "I manage a facility",
      lead: "You look after a greenhouse, a plant or a building and want to know what's happening without becoming an IT expert.",
    },
    integrators: {
      short: "Integrators",
      nav: "I install automation systems",
      lead: "Most automation projects are installed by one person and lived with by another. IO Driven separates those two jobs without running two products.",
    },
    developers: {
      short: "Developers",
      nav: "I build software and devices",
      lead: "You build your own hardware or connect IO Driven to other software. The platform takes care of the broker, rules, history and dashboards.",
    },
  } satisfies Record<RoleSlug, { short: string; nav: string; lead: string }>,
  close: {
    title: "Tell us what you want to watch and what should happen.",
    body: "Start free, or talk to an automation specialist. We reply within one working day.",
  },
  footer: {
    label: "Footer",
    tagline: "Monitoring and automation for real equipment",
    tryIt: "Try it",
    credits: "Photo credits",
    privacy: "Privacy",
  },
  credits: {
    eyebrow: "Photo credits",
    title: "Pictures on this site",
    lead: "All free to use: public domain, CC0, or Creative Commons with attribution.",
    photo: "Photo",
    author: "Author",
    licence: "Licence",
    source: "Source",
  },
};

export type CommonCopy = typeof en;

const es: CommonCopy = {
  nav: {
    label: "Sitio",
    industries: "Sectores",
    allIndustries: "Todos los sectores",
    how: "Cómo funciona",
    who: "Para quién es",
    devices: "Dispositivos",
    deployment: "Despliegue",
    try: "Pruébalo en vivo",
    menu: "Menú",
    more: "Más",
    talk: "Hablemos",
    createWorkspace: "Crear un espacio",
    signIn: "Iniciar sesión",
    openConsole: "Abrir la consola",
    skip: "Ir al contenido",
  },
  industries: {
    greenhouses: { tag: "Agricultura", title: "Invernaderos", watches: "Temperatura del aire, humedad" },
    tanks: { tag: "Agua", title: "Tanques y bombas", watches: "Nivel de agua, presión" },
    "cold-rooms": { tag: "Alimentos", title: "Cámaras frigoríficas", watches: "Temperatura, contacto de puerta" },
    machines: { tag: "Industria", title: "Máquinas y líneas", watches: "Vibración, corriente" },
  },
  roles: {
    "site-teams": {
      short: "Equipos de sitio",
      nav: "Administro una instalación",
      lead: "Cuidas un invernadero, una planta o un edificio y quieres saber qué pasa sin volverte experto en informática.",
    },
    integrators: {
      short: "Integradores",
      nav: "Instalo sistemas de automatización",
      lead: "La mayoría de los proyectos de automatización los instala una persona y los vive otra. IO Driven separa esos dos trabajos sin tener dos productos.",
    },
    developers: {
      short: "Desarrolladores",
      nav: "Desarrollo software y dispositivos",
      lead: "Construyes tu propio hardware o conectas IO Driven con otro software. La plataforma se encarga del broker, las reglas, el historial y los dashboards.",
    },
  },
  close: {
    title: "Cuéntanos qué quieres vigilar y qué debe pasar.",
    body: "Empieza gratis o habla con un especialista en automatización. Respondemos en un día hábil.",
  },
  footer: {
    label: "Pie de página",
    tagline: "Monitoreo y automatización para equipos reales",
    tryIt: "Pruébalo",
    credits: "Créditos de fotos",
    privacy: "Privacidad",
  },
  credits: {
    eyebrow: "Créditos de fotos",
    title: "Las imágenes de este sitio",
    lead: "Todas de uso libre: dominio público, CC0 o Creative Commons con atribución.",
    photo: "Foto",
    author: "Autor",
    licence: "Licencia",
    source: "Fuente",
  },
};

const COPY: Record<Locale, CommonCopy> = { en, es };

export function commonCopy(locale: Locale): CommonCopy {
  return COPY[locale];
}
