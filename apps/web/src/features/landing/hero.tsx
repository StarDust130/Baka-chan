import Link from "next/link";
import { ArrowUpRight, AudioLines } from "lucide-react";
import { HeroScene } from "./hero-scene";

export function Hero() {
  return (
    <section className="hero" id="top" aria-labelledby="hero-title">
      <div className="shell hero__inner">
        <div className="hero__copy">
          <p className="hero__eyebrow">
            <span className="hero__eyebrow-mark" aria-hidden="true" />
            The voice agent platform
          </p>
          <h1 className="hero__title" id="hero-title">
            Give intelligence
            <span className="hero__title-line">
              a voice<span className="hero__period">.</span>
            </span>
          </h1>
          <p className="hero__intro">
            Build AI voice agents that listen, understand your business, and
            turn conversations into action.
          </p>
          <div className="hero__actions">
            <Link className="btn" href="/sign-up">
              Start building <ArrowUpRight aria-hidden="true" />
            </Link>
            <Link className="btn btn--ghost" href="/demo/loan-agent">
              <AudioLines aria-hidden="true" /> Try live demo
            </Link>
          </div>
          <p className="bm-hero-note">Try a voice conversation directly in your browser.</p>
        </div>
      </div>
      <HeroScene />
    </section>
  );
}
