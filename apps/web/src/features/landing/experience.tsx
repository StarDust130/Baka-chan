import type { CSSProperties } from "react";
import Link from "next/link";
import { ArrowUpRight, Mic } from "lucide-react";
import { Reveal } from "./reveal";

const waveform = Array.from({ length: 56 }, (_, index) => {
  const distance = Math.abs(index - 27.5) / 27.5;
  return Math.round(12 + (1 - distance) * 42 + ((index * 17) % 9));
});

const phases = [
  {
    label: "Listening",
    copy: "Captures intent, context and the details that matter.",
  },
  {
    label: "Understanding",
    copy: "Grounds every answer in approved business knowledge.",
  },
  {
    label: "Responding",
    copy: "Moves the conversation toward a clear next step.",
  },
];

export function Experience() {
  return (
    <section
      className="section platform"
      id="platform"
      aria-labelledby="platform-title"
    >
      <div className="shell">
        <Reveal>
          <header className="section-intro">
            <div>
              <p className="eyebrow">
                <span className="eyebrow__mark" aria-hidden="true" />
                Reference agent
              </p>
              <h2 id="platform-title">
                A conversation that knows where it&apos;s going.
              </h2>
            </div>
            <p className="section-intro__copy">
              Meet Aangan, our reference agent for a business loan journey. It
              listens carefully, understands the context and responds with a
              useful next step.
            </p>
          </header>
        </Reveal>

        <Reveal delay={60}>
          <article className="voice-console">
            <div className="voice-console__bar">
              <div className="voice-console__identity">
                <span className="agent-mark" aria-hidden="true">
                  <span />
                  <span />
                  <span />
                  <span />
                </span>
                <span className="voice-console__name">Aangan</span>
                <span className="voice-console__role">Loan guidance</span>
              </div>
              <div className="voice-console__status">
                <span className="status-dot" aria-hidden="true" />
                Voice preview offline
              </div>
            </div>

            <div className="voice-console__body">
              <div className="voice-console__brief">
                <p className="console-kicker">Built for real conversations</p>
                <h3>Clear answers, grounded in the business.</h3>
                <p>
                  Aangan asks for the right details, explains the options in
                  plain language and keeps a human in control of the final
                  decision.
                </p>

                <dl className="fact-list">
                  <div className="fact-list__row">
                    <dt>Voice</dt>
                    <dd>Natural, patient and concise</dd>
                  </div>
                  <div className="fact-list__row">
                    <dt>Knowledge</dt>
                    <dd>Loan products and policy</dd>
                  </div>
                  <div className="fact-list__row">
                    <dt>Outcome</dt>
                    <dd>A confirmed next step</dd>
                  </div>
                </dl>

                <Link className="text-link" href="/dashboard/playground">
                  Explore the text playground
                  <ArrowUpRight aria-hidden="true" />
                </Link>
              </div>

              <div className="voice-stage">
                <div className="voice-stage__head">
                  <span>Voice session</span>
                  <span className="voice-stage__state">Not connected</span>
                </div>

                <div className="voice-stage__canvas">
                  <div className="voice-wave" aria-hidden="true">
                    {waveform.map((height, index) => (
                      <span
                        key={index}
                        style={
                          { "--bar-height": `${height}%` } as CSSProperties
                        }
                      />
                    ))}
                  </div>

                  <div className="voice-center">
                    <span className="voice-ring voice-ring--outer" />
                    <span className="voice-ring voice-ring--inner" />
                    <button
                      type="button"
                      className="voice-mic"
                      disabled
                      aria-describedby="voice-availability"
                      title="Voice sessions are not available yet"
                    >
                      <Mic aria-hidden="true" />
                      <span className="sr-only">
                        Microphone unavailable
                      </span>
                    </button>
                  </div>
                </div>

                <p className="voice-stage__notice" id="voice-availability">
                  Realtime voice is not connected in this build, and nothing
                  here is simulating a call. The text playground is still in
                  development.
                </p>
              </div>
            </div>

            <ul className="voice-phases">
              {phases.map((phase, index) => (
                <li className="voice-phase" key={phase.label}>
                  <span
                    className={`voice-phase__mark voice-phase__mark--${index + 1}`}
                    aria-hidden="true"
                  />
                  <div>
                    <strong>{phase.label}</strong>
                    <span>{phase.copy}</span>
                  </div>
                </li>
              ))}
            </ul>
          </article>
        </Reveal>
      </div>
    </section>
  );
}
