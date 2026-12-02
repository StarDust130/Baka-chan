import { OrganizationList } from "@clerk/nextjs";
import { auth } from "@clerk/nextjs/server";
import { redirect } from "next/navigation";
import { AuthShell } from "../../features/auth/auth-shell";
import { clerkAppearance } from "../../features/auth/clerk-appearance";

export default async function OnboardingPage() {
  const { userId, orgId } = await auth();

  if (!userId) {
    redirect("/sign-in");
  }

  if (orgId) {
    redirect("/dashboard");
  }

  return (
    <AuthShell
      eyebrow="Your team workspace"
      title="Choose where to begin."
      description="Select an organization you belong to, or create one for your team."
    >
      <OrganizationList
        afterCreateOrganizationUrl="/dashboard"
        afterSelectOrganizationUrl="/dashboard"
        appearance={clerkAppearance}
      />
    </AuthShell>
  );
}
