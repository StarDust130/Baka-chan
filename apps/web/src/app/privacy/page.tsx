import type { Metadata } from "next";
import Link from "next/link";
import { Brand } from "../../components/shared/brand";
import "./legal.css";

export const metadata: Metadata = { title: "Privacy Policy", description: "Placeholder privacy information for Baka-chan. Replace this page with reviewed policy text before launch." };

export default function Page() {
  return <main className="legal-page"><header><Link href="/" aria-label="Baka-chan home"><Brand /></Link></header><article><p className="legal-eyebrow">Baka-chan</p><h1>Privacy Policy</h1><p className="legal-lead">Placeholder privacy information for Baka-chan. Replace this page with reviewed policy text before launch.</p>        <section><h2>Information used</h2><p>Baka-chan may process account and organization details through Clerk, along with information needed to operate voice agent sessions.</p></section>
        <section><h2>Voice sessions</h2><p>Voice audio and conversation content may be sent to the configured realtime AI provider to provide the service. Session diagnostics may include technical events and usage information.</p></section>
        <section><h2>Storage and retention</h2><p>Data storage and retention depend on the enabled product features and deployment configuration. Durable conversation history is not described here; consult the final policy for actual retention details.</p></section>
        <section><h2>Questions</h2><p>Add the appropriate contact details for privacy questions before publishing this policy.</p></section><Link className="legal-home" href="/">Back to Baka-chan</Link></article><footer>© 2026 Baka-chan</footer></main>;
}
