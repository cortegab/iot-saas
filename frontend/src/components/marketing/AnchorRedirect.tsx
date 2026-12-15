"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

/* The landing used to be one page with sections (`/#how`, `/#uses`, …).
 * Links to those sections now open the page that took them over
 * (DESIGN.md §10). */
const MOVED: Record<string, string> = {
  how: "/how-it-works",
  safety: "/how-it-works#safety",
  faq: "/how-it-works#faq",
  uses: "/industries",
  who: "/for/site-teams",
  integrators: "/for/integrators",
  start: "/how-it-works",
  deployment: "/deployment",
};

export function AnchorRedirect() {
  const router = useRouter();
  useEffect(() => {
    const to = MOVED[window.location.hash.slice(1)];
    if (to) router.replace(to);
  }, [router]);
  return null;
}
