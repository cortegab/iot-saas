"use client";

import { useEffect } from "react";

const RELOAD_KEY = "iot-saas:chunk-reload";

function isStaleBuild(error: Error): boolean {
  return /ChunkLoadError|Loading chunk|Loading CSS chunk|Failed to fetch dynamically imported module/i.test(
    `${error.name} ${error.message}`,
  );
}

/** The last line before a blank page (QA W11-6). An error that reaches the
 * root replaces the whole layout, so this renders its own <html>. A stale
 * build (a tab opened before a deploy) reloads once to pick up the new one;
 * anything else says so and offers a reload, in both languages. */
export default function GlobalError({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  useEffect(() => {
    if (!isStaleBuild(error)) return;
    try {
      const last = Number(sessionStorage.getItem(RELOAD_KEY) ?? 0);
      if (Date.now() - last < 30_000) return;
      sessionStorage.setItem(RELOAD_KEY, String(Date.now()));
    } catch {
      // Storage blocked: reload anyway, once per render.
    }
    window.location.reload();
  }, [error]);

  const es = typeof navigator !== "undefined" && /^es\b/i.test(navigator.language);
  return (
    <html lang={es ? "es" : "en"}>
      <body style={{ margin: 0, fontFamily: "system-ui, sans-serif", background: "#f6f7f9", color: "#15161a" }}>
        <main style={{ minHeight: "100vh", display: "grid", placeItems: "center", padding: 24 }}>
          <div style={{ maxWidth: 420, textAlign: "center" }}>
            <h1 style={{ fontSize: 22, margin: "0 0 8px" }}>{es ? "Algo no cargó bien" : "Something didn't load"}</h1>
            <p style={{ margin: "0 0 20px", color: "#5b5e6b", fontSize: 14 }}>
              {es
                ? "Puede que la plataforma se haya actualizado mientras tenías esta pestaña abierta. Recargar lo resuelve."
                : "The platform may have been updated while this tab was open. Reloading fixes it."}
            </p>
            <button
              type="button"
              onClick={() => (isStaleBuild(error) ? window.location.reload() : reset())}
              style={{ background: "#4f46e5", color: "#fff", border: 0, borderRadius: 8, padding: "10px 18px", fontSize: 14, fontWeight: 600, cursor: "pointer" }}
            >
              {es ? "Recargar" : "Reload"}
            </button>
          </div>
        </main>
      </body>
    </html>
  );
}
