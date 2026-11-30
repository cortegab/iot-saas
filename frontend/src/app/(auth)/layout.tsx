"use client";

import { Suspense, useEffect, type ReactNode } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useAuth } from "@/hooks/useAuth";
import { AuthScreen } from "@/components/auth/AuthCard";
import { useT } from "@/lib/i18n";
import { safeNext } from "@/lib/safe-next";

// useSearchParams() needs a Suspense boundary, or `next build` refuses to
// prerender the page (`pnpm dev` doesn't check, so it only fails in prod).
// This one boundary also covers the pages below that read the query
// themselves (login's ?next, reset-password's ?token).
export default function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <Suspense fallback={null}>
      <AuthGate>{children}</AuthGate>
    </Suspense>
  );
}

function AuthGate({ children }: { children: ReactNode }) {
  const { status } = useAuth();
  const router = useRouter();
  const next = safeNext(useSearchParams().get("next"));

  useEffect(() => {
    if (status === "authenticated") router.replace(next);
  }, [status, router, next]);

  // Never a blank page while the redirect runs (QA W11-6): say where it goes,
  // with a link in case the client-side redirect doesn't happen.
  if (status === "authenticated") return <OpeningWorkspace href={next} />;

  return <AuthScreen>{children}</AuthScreen>;
}

function OpeningWorkspace({ href }: { href: string }) {
  const t = useT();
  return (
    <main className="grid min-h-screen place-items-center bg-canvas px-4 text-ink">
      <p className="flex flex-col items-center gap-2 text-sm text-ink-muted" role="status">
        {t("auth.opening")}
        <Link href={href} className="font-medium text-accent underline underline-offset-2">
          {t("auth.openingLink")}
        </Link>
      </p>
    </main>
  );
}
