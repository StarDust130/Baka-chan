import { SignIn } from "@clerk/nextjs";
import { auth } from "@clerk/nextjs/server";
import { redirect } from "next/navigation";
import { AuthShell } from "../../../../features/auth/auth-shell";
import { clerkAppearance } from "../../../../features/auth/clerk-appearance";

export default async function SignInPage() {
  const { userId, orgId } = await auth();

  if (userId) {
    redirect(orgId ? "/dashboard" : "/onboarding");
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
        signUpUrl="/sign-up"
        forceRedirectUrl="/dashboard"
        appearance={clerkAppearance}
      />
    </AuthShell>
  );
}
