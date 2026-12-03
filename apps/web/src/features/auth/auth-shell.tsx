import type { ReactNode } from "react";
import Image from "next/image";
import Link from "next/link";
import { ThemeToggle } from "../../components/shared/theme-switcher";
import { Brand } from "../../components/shared/brand";

type AuthShellProps = {
  children: ReactNode;
  description: string;
  eyebrow: string;
  title: string;
};

export function AuthShell({ children, description, eyebrow, title }: AuthShellProps) {
  return (
    <main className="auth-page" id="main">
      <section className="auth-panel" aria-labelledby="auth-title">
        <header className="auth-panel__top">
          <Link className="brand-link" href="/" aria-label="Baka-chan home">
            <Brand />
          </Link>
          <ThemeToggle />
        </header>

        <div className="auth-panel__content">
          <h1 className="sr-only" id="auth-title">{title}</h1>
          <div className="auth-panel__intro">
            <span className="auth-panel__eyebrow"><span aria-hidden="true" />{eyebrow}</span>
          </div>
          <div className="auth-panel__form">{children}</div>
        </div>

        <footer className="auth-panel__footer">
          <Link className="auth-panel__home" href="/">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m12 19-7-7 7-7M5 12h14" /></svg>
            Back to home
          </Link>
          <Link href="/privacy">Privacy</Link>
        </footer>
      </section>

      <aside className="auth-art" aria-label="About Baka-chan">
        <div className="auth-art__stars" aria-hidden="true" />
        <div className="auth-art__top">
          <span className="auth-art__label"><span aria-hidden="true" /> THE VOICE WORKSPACE</span>
          <span className="auth-art__index" aria-hidden="true">BAKA / 01</span>
        </div>
        <div className="auth-art__scene" aria-hidden="true">
          <div className="auth-art__orbit" />
          <Image className="auth-art__base" src="/artwork/buildings/pixel-tech-base.png" alt="" width={1273} height={939} sizes="(max-width: 960px) 1px, 42vw" />
          <Image className="auth-art__platform" src="/artwork/platforms/hover-platform-wide.png" alt="" width={1844} height={470} sizes="(max-width: 960px) 1px, 42vw" />
          <Image className="auth-art__mascot" src="/artwork/characters/mascot-red-scarf.png" alt="" width={1287} height={1222} sizes="(max-width: 960px) 1px, 15vw" />
          <Image className="auth-art__drone" src="/artwork/characters/drone-retro-mascot.png" alt="" width={1146} height={698} sizes="(max-width: 960px) 1px, 10vw" />
        </div>
        <div className="auth-art__copy">
          <p className="auth-art__headline">{title.replace(/\.$/, "")}<span aria-hidden="true">.</span></p>
          <p className="auth-art__description">{description}</p>
          <div className="auth-art__bottom">
            <span className="auth-art__caption"><span aria-hidden="true" /> Built for real conversations</span>
            <div className="auth-art__signal" aria-hidden="true">{[12, 20, 32, 16, 28, 12, 22].map((height, i) => <i key={i} style={{ height }} />)}</div>
          </div>
        </div>
      </aside>
    </main>
  );
}
