import { SignIn } from "@clerk/nextjs";
import { auth } from "@clerk/nextjs/server";
import { redirect } from "next/navigation";
import { AuthShell } from "../../../../features/auth/auth-shell";
import { clerkAppearance } from "../../../../features/auth/clerk-appearance";

export default async function SignInPage({ searchParams }: { searchParams: Promise<{ demo?: string; redirect_url?: string }> }) {
  const params = await searchParams;
  const demo = params.demo === "1" || params.redirect_url === "/demo/loan-agent";
  const { userId, orgId } = await auth();
  if (userId) redirect(demo ? "/demo/loan-agent" : orgId ? "/dashboard" : "/onboarding");

  return (
    <AuthShell eyebrow="Welcome back" title="Good to hear from you" description="Your agents, conversations and insights. All in one workspace.">
      <SignIn
        path="/sign-in"
        routing="path"
        signUpUrl={demo ? "/sign-up?demo=1" : "/sign-up"}
        forceRedirectUrl={demo ? "/demo/loan-agent" : "/dashboard"}
        appearance={clerkAppearance}
      />
    </AuthShell>
  );
}
