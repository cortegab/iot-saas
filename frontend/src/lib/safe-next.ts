import { HOME } from "@/lib/landing";

/** The origin a relative path is resolved against; any fixed origin works,
 * since only "is it still this origin" matters. */
const BASE = "https://app.invalid";

/** Only an in-app path may be a `?next=` redirect target. Browsers read `/\`
 * and `\\` as `//`, so a plain "starts with one slash" check let
 * `/\evil.example` send a freshly signed-in person to another site (QA
 * 2026-11-28). The path is resolved the way a browser would, and anything
 * that leaves this origin, or carries a backslash or control character, falls
 * back to home. */
export function safeNext(next: string | null): string {
  if (!next || !next.startsWith("/")) return HOME;
  if (/[\\\u0000-\u001f\u007f]/.test(next)) return HOME;
  let decoded = next;
  try {
    decoded = decodeURIComponent(next);
  } catch {
    return HOME;
  }
  if (decoded.startsWith("//") || /[\\\u0000-\u001f\u007f]/.test(decoded)) return HOME;
  let url: URL;
  try {
    url = new URL(next, BASE);
  } catch {
    return HOME;
  }
  if (url.origin !== BASE) return HOME;
  return url.pathname + url.search + url.hash;
}
