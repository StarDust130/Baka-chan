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

export function AuthShell({
  children,
  description,
  eyebrow,
  title,
}: AuthShellProps) {
  return (
    <main className="auth-page" id="main">
      <section className="auth-panel" aria-labelledby="auth-title">
        <div className="auth-panel__top">
          <Link className="brand-link" href="/" aria-label="Baka-chan home">
            <Brand />
          </Link>
          <ThemeToggle />
        </div>

        <div className="auth-panel__content">
          <p className="auth-panel__eyebrow">{eyebrow}</p>
          <h1 className="auth-panel__title" id="auth-title">
            {title}
          </h1>
          <p className="auth-panel__description">{description}</p>
          <div className="auth-panel__mobile-art" aria-hidden="true">
            <Image
              src="/artwork/characters/cat-robot-mascot.png"
              alt=""
              width={890}
              height={1045}
            />
          </div>
          <div className="auth-panel__form">{children}</div>
        </div>

        <Link className="auth-panel__home" href="/">
          Back to Baka-chan
        </Link>
      </section>

      <aside className="auth-art" aria-label="Baka-chan pixel-art world">
        <div className="auth-art__stars" aria-hidden="true" />
        <div className="auth-art__scene" aria-hidden="true">
          <Image
            className="auth-art__base"
            src="/artwork/buildings/pixel-tech-base.png"
            alt=""
            width={1273}
            height={939}
          />
          <Image
            className="auth-art__platform"
            src="/artwork/platforms/hover-platform-wide.png"
            alt=""
            width={1844}
            height={470}
          />
          <Image
            className="auth-art__mascot"
            src="/artwork/characters/mascot-red-scarf.png"
            alt=""
            width={1287}
            height={1222}
          />
          <Image
            className="auth-art__drone"
            src="/artwork/characters/drone-retro-mascot.png"
            alt=""
            width={1146}
            height={698}
          />
        </div>
        <p className="auth-art__caption">
          <span aria-hidden="true" />
          A little more wonder in every conversation.
        </p>
      </aside>
    </main>
  );
}
