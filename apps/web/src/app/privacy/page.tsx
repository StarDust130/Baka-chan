import type { Metadata } from "next";
import Link from "next/link";
import { Brand } from "../../components/shared/brand";
import "./legal.css";

export const metadata: Metadata = {
  title: "Privacy Policy",
  description: "How Baka-chan handles voice conversations and recordings.",
};

export default function Page() {
  return (
    <main className="legal-page">
      <header><Link href="/" aria-label="Baka-chan home"><Brand /></Link></header>
      <article>
        <p className="legal-eyebrow">Baka-chan</p>
        <h1>Privacy Policy</h1>
        <p className="legal-lead">How we handle information when you use our voice agents.</p>
        <section>
          <h2>Accounts and conversations</h2>
          <p>Clerk handles sign-in. When you call while signed in, Baka-chan associates the session with your verified account and applicable workspace. Our database stores call details, provider transcripts, collected information, outcomes, and technical metrics. Storage failures can leave a record incomplete. Anonymous demo calls do not create a saved conversation in Baka-chan.</p>
        </section>
        <section>
          <h2>Voice processing and recordings</h2>
          <p>During a call, your microphone audio is sent to the realtime AI provider so the agent can respond. By starting a signed-in call after the disclosure, you agree to recording when it is available. Your browser records your unmuted microphone and the assistant audio it plays, then uploads the recording to private Supabase Storage. Keep the page open until the upload finishes.</p>
        </section>
        <section>
          <h2>Access to saved calls</h2>
          <p>Conversation history is restricted to the signed-in owner within the authorized workspace or demo. Playback uses a temporary link. Anyone with that link can use it until it expires, so treat it as private. Use sample information in demos and avoid sharing passwords, identification numbers, or other sensitive details.</p>
        </section>
        <Link className="legal-home" href="/">Back to Baka-chan</Link>
      </article>
      <footer>© 2026 Baka-chan</footer>
    </main>
  );
}
