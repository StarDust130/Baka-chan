import type { Metadata } from "next";
import { LoanAgentDemo } from "../../../features/demo/loan-agent-demo";

export const metadata: Metadata = {
  title: "Aangan Loan Assistant | Voice demo",
  description: "Try the Aangan Loan Assistant voice demo from Baka-chan.",
};

export default function LoanAgentDemoPage() {
  return (
    <LoanAgentDemo
      apiBase={process.env.NEXT_PUBLIC_BAKA_API_URL ?? ""}
      authEnabled={Boolean(process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY)}
      showDiagnostics={process.env.NODE_ENV === "development"}
    />
  );
}
