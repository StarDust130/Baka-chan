import { Mic } from "lucide-react";
import Image from "next/image";
import Link from "next/link";
import { Brand } from "../../components/shared/brand";

export function PublicAgentPage({
  description,
  name,
  status,
}: {
  description: string;
  name: string;
  status: string;
}) {
  return (
    <main className="public-agent-page" id="main">
      <header className="public-agent-header">
        <Link className="brand-link" href="/" aria-label="Baka-chan home">
          <Brand />
        </Link>
        <span className="public-agent-header__label">Voice preview</span>
      </header>

      <section className="public-agent-content" aria-labelledby="public-agent-title">
        <div className="public-agent-copy">
          <p className="public-agent-copy__eyebrow">Baka-chan demonstration</p>
          <h1 id="public-agent-title">{name}</h1>
          <p className="public-agent-copy__description">{description}</p>
          <div className="public-agent-status" role="status">
            <span aria-hidden="true" />
            {status}
          </div>
          <button className="public-agent-microphone" type="button" disabled>
            <Mic aria-hidden="true" />
            Microphone unavailable
          </button>
          <p className="public-agent-note">
            Voice sessions are not connected yet. This page does not access your
            microphone or load private agent data.
          </p>
        </div>

        <div className="public-agent-art" aria-hidden="true">
          <Image
            src="/artwork/buildings/research-facility.png"
            alt=""
            width={1448}
            height={1086}
            priority
          />
          <Image
            className="public-agent-art__mascot"
            src="/artwork/characters/mascot-red-scarf.png"
            alt=""
            width={1287}
            height={1222}
          />
        </div>
      </section>

      <footer className="public-agent-footer">
        <span>Powered by</span>
        <Link href="/" aria-label="Baka-chan home">
          <Brand />
        </Link>
      </footer>
    </main>
  );
}
