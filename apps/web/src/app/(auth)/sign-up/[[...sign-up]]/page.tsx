import { SignUp } from "@clerk/nextjs";
import { auth } from "@clerk/nextjs/server";
import { redirect } from "next/navigation";
import { AuthShell } from "../../../../features/auth/auth-shell";
import { clerkAppearance } from "../../../../features/auth/clerk-appearance";

export default async function SignUpPage({ searchParams }: { searchParams: Promise<{ demo?: string; redirect_url?: string }> }) {
  const params = await searchParams;
  const demo = params.demo === "1" || params.redirect_url === "/demo/loan-agent";
  const { userId, orgId } = await auth();
  if (userId) redirect(demo ? "/demo/loan-agent" : orgId ? "/dashboard" : "/onboarding");

  return (
    <AuthShell eyebrow="Your next chapter" title="Give your ideas a voice" description="Build intelligent voice agents, test real conversations and bring your team along.">
      <SignUp
        path="/sign-up"
        routing="path"
        signInUrl={demo ? "/sign-in?demo=1" : "/sign-in"}
        forceRedirectUrl={demo ? "/demo/loan-agent" : "/dashboard"}
        appearance={clerkAppearance}
      />
    </AuthShell>
  );
}
