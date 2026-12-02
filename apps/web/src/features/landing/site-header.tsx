import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { Brand } from "../../components/shared/brand";
import { MobileMenu } from "./mobile-menu";

export function SiteHeader() {
  return (
    <header className="site-header">
      <div className="shell site-header__inner">
        <a className="brand-link" href="#top" aria-label="Baka-chan, back to top">
          <Brand />
        </a>

        <nav className="site-nav" aria-label="Primary navigation">
          <a className="nav-link" href="#platform">
            Platform
          </a>
          <a className="nav-link" href="#how-it-works">
            How it works
          </a>
          <a
            className="nav-link"
            href="https://github.com/StarDust130/baka-chan"
            target="_blank"
            rel="noreferrer"
          >
            GitHub
          </a>
        </nav>

        <div className="site-header__actions">
          <Link className="nav-link" href="/sign-in">
            Sign in
          </Link>
          <Link className="btn btn--small nav-cta" href="/sign-up">
            Start building
            <ArrowUpRight aria-hidden="true" />
          </Link>
          <MobileMenu />
        </div>
      </div>
    </header>
  );
}
