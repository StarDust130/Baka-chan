import type { Metadata } from "next";
import Link from "next/link";
import { Brand } from "../../components/shared/brand";
import "./legal.css";

export const metadata: Metadata = { title: "Terms of Service", description: "Placeholder terms for using Baka-chan. Replace this page with reviewed terms before launch." };

export default function Page() {
  return <main className="legal-page"><header><Link href="/" aria-label="Baka-chan home"><Brand /></Link></header><article><p className="legal-eyebrow">Baka-chan</p><h1>Terms of Service</h1><p className="legal-lead">Placeholder terms for using Baka-chan. Replace this page with reviewed terms before launch.</p>        <section><h2>Using the service</h2><p>Use Baka-chan only for lawful purposes and with appropriate authority to provide any information submitted to an agent.</p></section>
        <section><h2>Acceptable use</h2><p>Do not misuse the service, attempt unauthorized access, interfere with other users, or use agents to make consequential decisions without appropriate human review.</p></section>
        <section><h2>AI-generated responses</h2><p>Voice agents use AI providers and may produce inaccurate or incomplete responses. Verify important information independently.</p></section>
        <section><h2>Demo limitations</h2><p>Demo sessions may have time, usage, feature, and availability limits. Demos are for evaluation and do not constitute financial, legal, or other professional advice.</p></section>
        <section><h2>Questions</h2><p>Add the operator’s legal name and contact details before publishing final terms.</p></section><Link className="legal-home" href="/">Back to Baka-chan</Link></article><footer>© 2026 Baka-chan</footer></main>;
}
