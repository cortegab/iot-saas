import type { ReactNode } from "react";
import localFont from "next/font/local";
import "./globals.css";
import { serverLocale } from "@/lib/i18n-server";
import { AuthProvider } from "@/lib/auth-context";
import { I18nProvider } from "@/lib/i18n";
import { ToastProvider } from "@/components/ui/Toast";

/* Type system (docs/design/DESIGN.md §3): Geist for display, UI and readouts;
 * Geist Mono for keys, topics, payloads and times in chips. Exposed as CSS vars
 * on <html> and wired into Tailwind's font tokens in globals.css.
 *
 * Self-hosted (app/fonts, SIL OFL 1.1), not next/font/google: a dev server or
 * build that starts without network would otherwise fall back to system fonts
 * for its whole life (wider, and the mono names in a generic monospace). */
const Geist = localFont({
  src: "./fonts/geist-latin.woff2",
  weight: "100 900",
  variable: "--ff-sans",
  display: "swap",
  fallback: ["ui-sans-serif", "system-ui", "-apple-system", "Segoe UI", "sans-serif"],
});

const GeistMono = localFont({
  src: "./fonts/geist-mono-latin.woff2",
  weight: "100 900",
  variable: "--ff-mono",
  display: "swap",
  fallback: ["ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
});

/* Runs before first paint: apply the saved theme, or fall back to the OS
 * preference, by toggling `.dark` on <html> (light is the unclassed default).
 * Inline and dependency-free — next/script does not guarantee pre-paint
 * execution. Paired with suppressHydrationWarning on <html> (the class
 * attribute is the only diff). */
const THEME_INIT = `(function(){try{var t=localStorage.getItem('iot-saas:theme');var d=t?t==='dark':window.matchMedia('(prefers-color-scheme: dark)').matches;document.documentElement.classList.toggle('dark',d);}catch(e){}})();`;

/** After a deploy, a tab opened before it still runs the old build. Its next
 * navigation asks for script chunks the new server no longer has, React can't
 * render, and the page stays blank (QA W11-6; seen on /login twice). When a
 * Next.js script fails to load, reload the page once to pick up the new
 * build. sessionStorage stops a loop if the reload doesn't help. */
const CHUNK_RELOAD = `(function(){var K='iot-saas:chunk-reload';function stale(m){return /ChunkLoadError|Loading chunk|Loading CSS chunk|Failed to fetch dynamically imported module|Importing a module script failed/i.test(String(m||''));}function reload(){try{var last=+sessionStorage.getItem(K)||0;if(Date.now()-last<30000)return;sessionStorage.setItem(K,String(Date.now()));}catch(e){}location.reload();}window.addEventListener('error',function(e){var t=e&&e.target;if(t&&t.tagName==='SCRIPT'&&/\\/_next\\//.test(t.src||'')){reload();return;}if(stale(e&&(e.message||(e.error&&e.error.name)))){reload();}},true);window.addEventListener('unhandledrejection',function(e){var r=e&&e.reason;if(stale(r&&(r.name+' '+r.message)))reload();});})();`;

export const metadata = {
  title: "IO Driven",
  description: "IoT telemetry, rules, and actuator control",
};

export default async function RootLayout({ children }: { children: ReactNode }) {
  // DESIGN.md §11a: the saved language (cookie), else the browser's, so the
  // first paint is already in the reader's language. Reading the request
  // makes pages render per request rather than at build time.
  const locale = await serverLocale();
  return (
    <html lang={locale} className={`${Geist.variable} ${GeistMono.variable}`} suppressHydrationWarning>
      <body className="m-0 min-h-screen">
        {/* First child of <body>: runs synchronously during parse, before any
            body content paints, so the theme is right on first frame. React 19
            won't hoist an inline script, and a <script> child of <html> is
            invalid — <body> is the correct spot in the App Router. */}
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT }} />
        <script dangerouslySetInnerHTML={{ __html: CHUNK_RELOAD }} />
        <I18nProvider initialLocale={locale}>
          <AuthProvider>
            <ToastProvider>{children}</ToastProvider>
          </AuthProvider>
        </I18nProvider>
      </body>
    </html>
  );
}
