import type { Metadata } from "next";
import { LoanAgentDemo } from "../../../features/demo/loan-agent-demo";

export const metadata: Metadata = {
  title: "Aangan Loan Assistant | Voice demo",
  description: "Try the Aangan Loan Assistant voice demo from Baka-chan.",
};

function getConfiguredPhone() {
  const display = process.env.NEXT_PUBLIC_AANGAN_DEMO_PHONE?.trim();
  if (!display) return null;

  const normalized = display.replace(/[\s().-]/g, "");
  if (!/^\+?\d{7,15}$/.test(normalized)) return null;

  return { display, href: `tel:${normalized}` };
}

export default function LoanAgentDemoPage() {
  return (
    <LoanAgentDemo
      phone={getConfiguredPhone()}
      apiBase={process.env.NEXT_PUBLIC_BAKA_API_URL ?? "http://127.0.0.1:8000"}
      authEnabled={Boolean(process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY)}
      showDiagnostics={process.env.NODE_ENV === "development"}
    />
  );
}
