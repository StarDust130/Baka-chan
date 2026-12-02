import { auth } from "@clerk/nextjs/server";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import type { ReactNode } from "react";
import { DashboardShell } from "../../features/dashboard/dashboard-shell";

export default async function DashboardLayout({
  children,
}: {
  children: ReactNode;
}) {
  const { userId, orgId } = await auth();

  if (!userId) redirect("/sign-in");
  if (!orgId) redirect("/onboarding");

  const cookieStore = await cookies();
  const initialCollapsed =
    cookieStore.get("baka-dashboard-sidebar")?.value === "collapsed";
  const initialHireMeDismissed =
    cookieStore.get("baka-dashboard-hire-me-dismissed")?.value === "true";

  return (
    <DashboardShell
      initialCollapsed={initialCollapsed}
      initialHireMeDismissed={initialHireMeDismissed}
    >
      {children}
    </DashboardShell>
  );
}
