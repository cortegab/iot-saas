"use client";

import Link from "next/link";
import { ChevronRight } from "lucide-react";
import { useAuth } from "@/hooks/useAuth";
import { commonCopy } from "@/lib/marketing/copy/common";
import { useLocale } from "@/lib/i18n";
import { nightButtonClassName } from "./night";

/** The public site's self-serve sign-up (DESIGN.md §10). Hidden for a visitor
 * who is already signed in: they get Open console instead. */
export function CreateWorkspaceButton({ size = "lg" }: { size?: "md" | "lg" }) {
  const { status } = useAuth();
  const c = commonCopy(useLocale());
  if (status === "authenticated") return null;
  return (
    <Link href="/register" className={nightButtonClassName({ size })}>
      {c.nav.createWorkspace} <ChevronRight aria-hidden size={16} />
    </Link>
  );
}
