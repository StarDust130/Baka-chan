"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowUpRight, Menu, X } from "lucide-react";
import { GitHubIcon } from "./github-icon";

const links = [
  { href: "#platform", label: "Platform" },
  { href: "#how-it-works", label: "How it works" },
];

export function MobileMenu({ signedIn }: { signedIn: boolean | null }) {
  const [open, setOpen] = useState(false);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;

    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    const desktop = window.matchMedia("(min-width: 901px)");

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setOpen(false);
      triggerRef.current?.focus();
    };

    const handleViewportChange = (event: MediaQueryListEvent) => {
      if (event.matches) setOpen(false);
    };

    window.addEventListener("keydown", handleKeyDown);
    desktop.addEventListener("change", handleViewportChange);
    panelRef.current?.querySelector<HTMLElement>("a")?.focus();

    return () => {
      document.body.style.overflow = previousOverflow;
      window.removeEventListener("keydown", handleKeyDown);
      desktop.removeEventListener("change", handleViewportChange);
    };
  }, [open]);

  return (
    <div className="mobile-menu">
      <button
        ref={triggerRef}
        type="button"
        className="mobile-menu__trigger"
        aria-expanded={open}
        aria-controls="mobile-navigation"
        onClick={() => setOpen((value) => !value)}
      >
        {open ? <X aria-hidden="true" /> : <Menu aria-hidden="true" />}
        <span className="sr-only">{open ? "Close menu" : "Open menu"}</span>
      </button>

      {open ? (
        <div className="mobile-menu__panel" id="mobile-navigation" ref={panelRef}>
          <nav className="mobile-menu__nav" aria-label="Mobile navigation">
            {links.map((link) => (
              <a
                key={link.href}
                className="mobile-menu__link"
                href={link.href}
                onClick={() => setOpen(false)}
              >
                {link.label}
              </a>
            ))}
            <a
              className="mobile-menu__link"
              href="https://github.com/StarDust130/baka-chan"
              target="_blank"
              rel="noreferrer"
              onClick={() => setOpen(false)}
            >
              GitHub
              <GitHubIcon />
            </a>
            {signedIn === false && <Link
              className="mobile-menu__link"
              href="/sign-in"
              onClick={() => setOpen(false)}
            >
              Sign in
            </Link>}
          </nav>

          {signedIn !== null && <Link
            className="btn mobile-menu__cta"
            href={signedIn ? "/dashboard" : "/sign-up"}
            onClick={() => setOpen(false)}
          >
            {signedIn ? "Dashboard" : "Start building"}
            <ArrowUpRight aria-hidden="true" />
          </Link>}
        </div>
      ) : null}
    </div>
  );
}
