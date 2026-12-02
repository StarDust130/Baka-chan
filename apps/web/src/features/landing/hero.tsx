import Link from "next/link";
import { ArrowDown, ArrowUpRight } from "lucide-react";
import { HeroScene } from "./hero-scene";

export function Hero() {
  return (
    <section className="hero" id="top" aria-labelledby="hero-title">
      <div className="shell hero__inner">
        <div className="hero__copy">
          <p className="hero__eyebrow">
            <span className="hero__eyebrow-mark" aria-hidden="true" />
            Conversational voice agents
          </p>

          <h1 className="hero__title" id="hero-title">
            Give intelligence
            <span className="hero__title-line">
              a voice<span className="hero__period">.</span>
            </span>
          </h1>

          <p className="hero__intro">
            Create intelligent voice agents that listen, understand and act on
            your business knowledge.
          </p>

          <div className="hero__actions">
            <Link className="btn" href="/sign-up">
              Start building
              <ArrowUpRight aria-hidden="true" />
            </Link>
            <Link className="btn btn--ghost" href="/demo/aangan">
              Try live demo
              <ArrowDown aria-hidden="true" />
            </Link>
          </div>
        </div>
      </div>

      <HeroScene />
    </section>
  );
}
