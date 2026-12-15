"use client";

import Link from "next/link";
import { useAuth } from "@/hooks/useAuth";
import { HOME } from "@/lib/landing";
import { nightButtonClassName } from "./night";
import { commonCopy } from "@/lib/marketing/copy/common";
import { useLocale } from "@/lib/i18n";

/** The public site's sign-in action, on the night surfaces. A visitor who is
 * already signed in gets "Open console" instead of a login form they don't
 * need — the label always says where it goes. */
export function EnterButton({ size = "md" }: { size?: "md" | "lg" }) {
  const { status } = useAuth();
  const authenticated = status === "authenticated";
  const c = commonCopy(useLocale());
  return (
    <Link href={authenticated ? HOME : "/login"} className={nightButtonClassName({ kind: "ghost", size })}>
      {authenticated ? c.nav.openConsole : c.nav.signIn}
    </Link>
  );
}
