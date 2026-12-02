import { SignUp } from "@clerk/nextjs";
import { auth } from "@clerk/nextjs/server";
import { redirect } from "next/navigation";
import { AuthShell } from "../../../../features/auth/auth-shell";
import { clerkAppearance } from "../../../../features/auth/clerk-appearance";

export default async function SignUpPage() {
  const { userId, orgId } = await auth();

  if (userId) {
    redirect(orgId ? "/dashboard" : "/onboarding");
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
        signInUrl="/sign-in"
        forceRedirectUrl="/dashboard"
        appearance={clerkAppearance}
      />
    </AuthShell>
  );
}
