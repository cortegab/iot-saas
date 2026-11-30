"use client";

import { useSyncExternalStore } from "react";
import { usePathname } from "next/navigation";

function subscribe(onChange: () => void): () => void {
  window.addEventListener("popstate", onChange);
  return () => window.removeEventListener("popstate", onChange);
}

/** One query-string value, read from the address bar after hydration:
 * `undefined` until then (server render and the first client pass), then the
 * value or null. Unlike useSearchParams() it never suspends, so a page using
 * it needs no Suspense boundary. The auth pages' boundary (fallback null) got
 * stuck in the production build on landing → Sign in → Back → Sign in and left
 * /login blank (2026-11-30). */
export function useQueryParam(name: string): string | null | undefined {
  // Re-render on client-side navigations, which don't fire popstate.
  usePathname();
  return useSyncExternalStore(
    subscribe,
    () => new URLSearchParams(window.location.search).get(name),
    () => undefined,
  );
}
