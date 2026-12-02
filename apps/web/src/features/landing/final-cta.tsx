import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { Reveal } from "./reveal";

export function FinalCta() {
  return (
    <section className="closing" id="start" aria-labelledby="closing-title">
      <div className="shell closing__inner">
        <Reveal className="closing__content">
          <h2 id="closing-title">
            Your next conversation starts here
            <span className="closing__period">.</span>
          </h2>
          <div className="closing__action">
            <Link className="btn" href="/sign-up">
              Start building
              <ArrowUpRight aria-hidden="true" />
            </Link>
          </div>
        </Reveal>
      </div>
    </section>
  );
}
