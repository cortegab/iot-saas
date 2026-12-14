"use client";

import Link from "next/link";
import { ChevronRight } from "lucide-react";
import { useAuth } from "@/hooks/useAuth";
import { commonCopy } from "@/lib/marketing/copy/common";
import { useLocale } from "@/lib/i18n";
import { buttonClassName } from "@/components/ui/Button";
import { nightButtonClassName } from "./night";

/** The public site's self-serve sign-up (DESIGN.md §10). Hidden for a visitor
 * who is already signed in: they get Open console instead. */
/** `tone="light"` is the app's primary button, for light page sections. */
export function CreateWorkspaceButton({ size = "lg", tone = "night" }: { size?: "md" | "lg"; tone?: "night" | "light" }) {
  const { status } = useAuth();
  const c = commonCopy(useLocale());
  if (status === "authenticated") return null;
  return (
    <Link href="/register" className={tone === "night" ? nightButtonClassName({ size }) : buttonClassName({ variant: "primary" })}>
      {c.nav.createWorkspace} <ChevronRight aria-hidden size={16} />
    </Link>
  );
}
