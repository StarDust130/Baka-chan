import Link from "next/link";
import { ArrowUp } from "lucide-react";
import { Brand } from "../../components/shared/brand";
import { GitHubIcon } from "./github-icon";
import { ThemeSwitcher } from "../../components/shared/theme-switcher";

export function SiteFooter() {
  return (
    <footer className="site-footer">
      <div className="shell">
        <div className="site-footer__top">
          <div className="footer-brand">
            <a
              className="brand-link"
              href="#top"
              aria-label="Baka-chan, back to top"
            >
              <Brand />
            </a>
            <p>Intelligent voice agents for real conversations.</p>
          </div>

          <nav className="footer-nav" aria-label="Footer navigation">
            <a href="#platform">Platform</a>
            <a href="#how-it-works">How it works</a>
            <Link href="/dashboard/playground">Playground</Link>
            <Link href="/privacy">Privacy Policy</Link>
            <Link href="/terms">Terms of Service</Link>
            <a
              href="https://github.com/StarDust130/baka-chan"
              target="_blank"
              rel="noreferrer"
            >
              GitHub
              <GitHubIcon />
            </a>
          </nav>

          <div className="footer-theme">
            <span className="footer-label">Theme</span>
            <ThemeSwitcher />
          </div>
        </div>

        <div className="site-footer__bottom">
          <p>© 2026 Baka-chan</p>
          <p>Built for conversation.</p>
          <a className="footer-top" href="#top">
            Back to top
            <ArrowUp aria-hidden="true" />
          </a>
        </div>
      </div>
    </footer>
  );
}
