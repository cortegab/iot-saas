import { cn } from "@/lib/cn";
import type { Status } from "@/lib/marketing/copy/industries";

/** Device and integration status on the public pages (DESIGN.md §10),
 * following docs/SCOPE.md: Works today · Your firmware · Planned. */
export function StatusChip({ status, label }: { status: Status; label: string }) {
  return (
    <span className={cn("inline-flex items-center gap-1.5 whitespace-nowrap text-[12.5px] font-medium", status === "native" ? "text-status-online" : status === "contract" ? "text-accent" : "text-status-unknown")}>
      <span aria-hidden className={cn("h-2 w-2 rounded-full", status === "planned" ? "border border-current" : "bg-current")} />
      {label}
    </span>
  );
}
