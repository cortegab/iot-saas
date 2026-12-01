"use client";

import { useEffect, useRef, useState } from "react";
import { Menu, X } from "lucide-react";

/** The landing header's section links when they don't fit in one row
 * (below xl): a menu button that opens them as a panel under the header.
 * Closes on a link, Escape, or a click outside. */
export function SectionsMenu({ label, items, className }: { label: string; items: [string, string][]; className?: string }) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpen(false);
        button.current?.focus();
      }
    };
    const onDown = (e: PointerEvent) => {
      if (!root.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("pointerdown", onDown);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("pointerdown", onDown);
    };
  }, [open]);

  return (
    <div ref={root} className={className}>
      <button
        ref={button}
        type="button"
        aria-label={label}
        aria-expanded={open}
        aria-controls="landing-sections-menu"
        onClick={() => setOpen((v) => !v)}
        className="night-ghost inline-flex h-[38px] w-[38px] items-center justify-center rounded-[10px]"
      >
        {open ? <X size={18} /> : <Menu size={18} />}
      </button>
      <nav
        id="landing-sections-menu"
        aria-label={label}
        hidden={!open}
        className="absolute inset-x-0 top-full border-b border-[rgba(148,163,184,0.14)] bg-[#090d1b] shadow-[0_18px_40px_rgba(0,0,0,0.35)]"
      >
        <ul className="mx-auto grid w-full max-w-[1180px] gap-0.5 px-4 py-3 sm:grid-cols-2 md:grid-cols-3 md:px-6">
          {items.map(([id, text]) => (
            <li key={id}>
              <a
                href={`#${id}`}
                onClick={() => setOpen(false)}
                className="block rounded-lg px-3 py-2.5 text-[15px] text-[#b8c4d6] hover:bg-[rgba(148,163,184,0.12)] hover:text-white"
              >
                {text}
              </a>
            </li>
          ))}
        </ul>
      </nav>
    </div>
  );
}
