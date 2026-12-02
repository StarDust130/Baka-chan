"use client";

import Image from "next/image";
import Link from "next/link";

type StateKind = "missing" | "error" | "access" | "connection";

type ErrorStateProps = {
  description: string;
  homeHref?: string;
  homeLabel?: string;
  kind: StateKind;
  onRetry?: () => void;
  secondaryHref?: string;
  secondaryLabel?: string;
  title: string;
};

const stateArtwork: Record<
  StateKind,
  { src: string; width: number; height: number }
> = {
  missing: {
    src: "/artwork/characters/mascot-red-scarf.png",
    width: 1287,
    height: 1222,
  },
  error: {
    src: "/artwork/characters/mascot-confident.png",
    width: 1313,
    height: 1198,
  },
  access: {
    src: "/artwork/buildings/research-facility.png",
    width: 1448,
    height: 1086,
  },
  connection: {
    src: "/artwork/characters/drone-cute.png",
    width: 1536,
    height: 1024,
  },
};

export function ErrorState({
  description,
  homeHref = "/",
  homeLabel = "Back to Baka-chan",
  kind,
  onRetry,
  secondaryHref,
  secondaryLabel,
  title,
}: ErrorStateProps) {
  const artwork = stateArtwork[kind];

  return (
    <main className="app-state" id="main">
      <section className="app-state__content" aria-labelledby="app-state-title">
        <div className={`state-art state-art--${kind}`} aria-hidden="true">
          <Image
            className="state-art__image"
            src={artwork.src}
            alt=""
            width={artwork.width}
            height={artwork.height}
          />
          <span className={`state-art__mark state-art__mark--${kind}`} />
        </div>
        <p className="app-state__eyebrow">Baka-chan signal</p>
        <h1 className="app-state__title" id="app-state-title">
          {title}
        </h1>
        <p className="app-state__description">{description}</p>
        <div className="app-state__actions">
          {onRetry ? (
            <button className="btn" type="button" onClick={onRetry}>
              Try again
            </button>
          ) : null}
          {secondaryHref && secondaryLabel ? (
            <Link className="btn btn--ghost" href={secondaryHref}>
              {secondaryLabel}
            </Link>
          ) : null}
          <Link className="btn btn--ghost" href={homeHref}>
            {homeLabel}
          </Link>
        </div>
      </section>
    </main>
  );
}

export function AccessDeniedState() {
  return (
    <ErrorState
      kind="access"
      title="This workspace is locked."
      description="Your account does not have access to this area. Check that you are using the right organization or ask its administrator for access."
      secondaryHref="/dashboard"
      secondaryLabel="Return to dashboard"
    />
  );
}

export function ConnectionState({
  description = "Check your internet connection, then try again. If you were submitting a change, confirm its status before retrying.",
  onRetry,
  title = "We lost the signal.",
}: {
  description?: string;
  onRetry?: () => void;
  title?: string;
}) {
  return (
    <ErrorState
      kind="connection"
      title={title}
      description={description}
      onRetry={onRetry ?? (() => window.location.reload())}
    />
  );
}
