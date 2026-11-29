import Link from "next/link";
import { BrandMark } from "@/components/brand/BrandMark";
import { buttonClassName } from "@/components/ui/Button";
import { serverLocale } from "@/lib/i18n-server";

const COPY = {
  en: { title: "Page not found", body: "The link may be old, or the page was moved.", home: "Go to iodriven.tech", app: "Open the console" },
  es: { title: "No encontramos esta página", body: "Puede que el enlace sea antiguo o que la página se haya movido.", home: "Ir a iodriven.tech", app: "Abrir la consola" },
} as const;

/** 404 (QA 2026-11-28): Next's default page had no landmarks and no way back. */
export default async function NotFound() {
  const c = COPY[await serverLocale()];
  return (
    <main className="grid min-h-screen place-items-center bg-canvas px-4 py-10 text-ink">
      <div className="flex max-w-md flex-col items-center gap-4 text-center">
        <BrandMark />
        <p className="font-mono text-sm text-ink-muted">404</p>
        <h1 className="text-balance text-2xl font-semibold tracking-[-0.02em]">{c.title}</h1>
        <p className="text-sm text-ink-muted">{c.body}</p>
        <div className="mt-2 flex flex-wrap justify-center gap-2.5">
          <Link href="/" className={buttonClassName({ variant: "secondary" })}>
            {c.home}
          </Link>
          <Link href="/home" className={buttonClassName({ variant: "primary" })}>
            {c.app}
          </Link>
        </div>
      </div>
    </main>
  );
}
