"use client";

import { useUser } from "@clerk/nextjs";
import Link from "next/link";
import { Brand } from "../../components/shared/brand";
import { MobileMenu } from "./mobile-menu";

export function SiteHeader() {
  if (!process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY) {
    return <Header signedIn={false} />;
  }
  return <AuthenticatedHeader />;
}

function AuthenticatedHeader() {
  const { isLoaded, isSignedIn } = useUser();
  return <Header signedIn={isLoaded ? Boolean(isSignedIn) : null} />;
}

function Header({ signedIn }: { signedIn: boolean | null }) {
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
          {signedIn === false && <Link className="nav-link" href="/sign-in">
            Sign in
          </Link>}
          {signedIn !== null && <Link className="btn btn--small nav-cta" href={signedIn ? "/dashboard" : "/sign-up"}>
            {signedIn ? "Dashboard" : "Start building"}

          </Link>}
          <MobileMenu signedIn={signedIn} />
        </div>
      </div>
    </header>
  );
}
