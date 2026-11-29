"use client";

import { useRouter } from "next/navigation";
import { LOCALES, LOCALE_NAMES, type Locale } from "@iodriven/shared/i18n";
import { useApi } from "@/hooks/useApi";
import { useAuth } from "@/hooks/useAuth";
import { cn } from "@/lib/cn";
import { useApplyLocale, useLocale } from "@/lib/i18n";

/** EN · ES on the public and account pages (DESIGN.md §10). Shows the page in
 * that language at once (the cookie the server reads, then a refresh so
 * server-rendered pages follow) and, when someone is signed in, saves it to
 * their account like Settings → Language does. */
export function LanguageSwitch({ tone = "plain", className }: { tone?: "night" | "plain"; className?: string }) {
  const locale = useLocale();
  const apply = useApplyLocale();
  const router = useRouter();
  const api = useApi();
  const { status } = useAuth();

  function choose(next: Locale) {
    if (next === locale) return;
    apply(next);
    router.refresh();
    if (status === "authenticated") void api.patch("/auth/me", { locale: next }).catch(() => undefined);
  }

  return (
    <div role="group" aria-label="Language · Idioma" className={cn("flex items-center gap-0.5 text-xs", className)}>
      {LOCALES.map((l, i) => (
        <span key={l} className="flex items-center">
          {i > 0 && <span aria-hidden className={tone === "night" ? "px-0.5 text-night-faint" : "px-0.5 text-ink-muted"}>·</span>}
          <button
            type="button"
            lang={l}
            aria-pressed={l === locale}
            aria-label={LOCALE_NAMES[l]}
            title={LOCALE_NAMES[l]}
            onClick={() => choose(l)}
            className={cn(
              "rounded-md px-1.5 py-1 font-medium uppercase tracking-[0.06em]",
              tone === "night"
                ? l === locale
                  ? "text-white"
                  : "text-night-muted hover:text-white"
                : l === locale
                  ? "text-ink"
                  : "text-ink-muted hover:text-ink",
            )}
          >
            {l}
          </button>
        </span>
      ))}
    </div>
  );
}
