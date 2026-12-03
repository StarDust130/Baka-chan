import { SignIn } from "@clerk/nextjs";
import { auth } from "@clerk/nextjs/server";
import { redirect } from "next/navigation";
import { AuthShell } from "../../../../features/auth/auth-shell";
import { clerkAppearance } from "../../../../features/auth/clerk-appearance";

export default async function SignInPage({ searchParams }: { searchParams: Promise<{ demo?: string }> }) {
  const demo = (await searchParams).demo === "1";
  const { userId, orgId } = await auth();

  if (userId) {
    redirect(demo ? "/demo/loan-agent" : orgId ? "/dashboard" : "/onboarding");
  }

  return (
    <AuthShell
      eyebrow="Welcome back"
      title="Your next idea is waiting."
      description="Sign in to pick up where your team left off."
    >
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
