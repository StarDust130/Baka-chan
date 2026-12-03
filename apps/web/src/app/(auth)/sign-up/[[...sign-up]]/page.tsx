import { SignUp } from "@clerk/nextjs";
import { auth } from "@clerk/nextjs/server";
import { redirect } from "next/navigation";
import { AuthShell } from "../../../../features/auth/auth-shell";
import { clerkAppearance } from "../../../../features/auth/clerk-appearance";

export default async function SignUpPage({ searchParams }: { searchParams: Promise<{ demo?: string }> }) {
  const demo = (await searchParams).demo === "1";
  const { userId, orgId } = await auth();

  if (userId) {
    redirect(demo ? "/demo/loan-agent" : orgId ? "/dashboard" : "/onboarding");
  }

  return (
    <AuthShell
      eyebrow="Make room for what's next"
      title="Let's build something thoughtful."
      description="Create your account, then bring your team into the conversation."
    >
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
