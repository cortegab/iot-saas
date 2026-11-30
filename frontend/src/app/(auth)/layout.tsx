"use client";

import { useEffect, type ReactNode } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useAuth } from "@/hooks/useAuth";
import { AuthScreen } from "@/components/auth/AuthCard";
import { useT } from "@/lib/i18n";
import { safeNext } from "@/lib/safe-next";
import { useQueryParam } from "@/lib/use-query-param";

// No Suspense boundary: the query (login's ?next, reset-password's ?token) is
// read with useQueryParam, which never suspends. The old boundary had a null
// fallback that stayed on screen in the production build after Back → Sign in.
export default function AuthLayout({ children }: { children: ReactNode }) {
  return <AuthGate>{children}</AuthGate>;
}

function AuthGate({ children }: { children: ReactNode }) {
  const { status } = useAuth();
  const router = useRouter();
  const nextParam = useQueryParam("next");
  const next = safeNext(nextParam ?? null);

  useEffect(() => {
    // Wait until ?next= is read, or a deep link would land on home instead.
    if (status === "authenticated" && nextParam !== undefined) router.replace(next);
  }, [status, router, next, nextParam]);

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
