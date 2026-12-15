/**
 * The "Talk to us" contact dialog's copy (TalkToUsDialog, DESIGN.md §10):
 * opened from the header, the close band and the pages. `es` is typed
 * against `en`.
 */
import type { Locale } from "@iodriven/shared/i18n";

const en = {
  talk: {
    options: ["Shared cloud", "Dedicated cloud", "On-premise"] as [string, string, string],
    title: "Talk to us",
    description: "Tell us a little about your sites. We reply within one working day.",
    needName: "Tell us your name.",
    needEmail: "Enter a work email we can reply to.",
    needCompany: "Which company or site is this for?",
    failed: "Couldn't send it. Try again in a moment.",
    thanks: "Thanks, we've got it",
    replyTo: "We reply within one working day, to {email}.",
    close: "Close",
    cancel: "Cancel",
    sending: "Sending…",
    send: "Send",
    name: "Name",
    email: "Work email",
    company: "Company or site",
    interested: "Interested in",
    notSure: "Not sure yet",
    devices: "Devices, roughly",
    sizes: ["Fewer than 100", "100 to 500", "500 to 1,000", "More than 1,000"] as [string, string, string, string],
    else: "Anything else",
    elsePlaceholder: "Sites, equipment (OPC UA, Modbus…), network constraints",
  },
};

export type ContactCopy = typeof en;

const es: ContactCopy = {
  talk: {
    options: ["Nube compartida", "Nube dedicada", "En sitio"],
    title: "Hablemos",
    description: "Cuéntanos un poco de tus sitios. Respondemos en un día hábil.",
    needName: "Dinos tu nombre.",
    needEmail: "Escribe un correo de trabajo al que podamos responder.",
    needCompany: "¿Para qué empresa o sitio es?",
    failed: "No se pudo enviar. Inténtalo en un momento.",
    thanks: "Gracias, ya lo recibimos",
    replyTo: "Respondemos en un día hábil, a {email}.",
    close: "Cerrar",
    cancel: "Cancelar",
    sending: "Enviando…",
    send: "Enviar",
    name: "Nombre",
    email: "Correo de trabajo",
    company: "Empresa o sitio",
    interested: "Te interesa",
    notSure: "Aún no lo sé",
    devices: "Dispositivos, aproximadamente",
    sizes: ["Menos de 100", "De 100 a 500", "De 500 a 1,000", "Más de 1,000"],
    else: "Algo más",
    elsePlaceholder: "Sitios, equipos (OPC UA, Modbus…), restricciones de red",
  },
};

const COPY: Record<Locale, ContactCopy> = { en, es };

export function contactCopy(locale: Locale): ContactCopy {
  return COPY[locale];
}
