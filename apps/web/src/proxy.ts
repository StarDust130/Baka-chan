import { clerkMiddleware, createRouteMatcher } from "@clerk/nextjs/server";
import { NextResponse } from "next/server";

const isProtectedRoute = createRouteMatcher([
  "/dashboard(.*)",
  "/onboarding(.*)",
]);

const personalDashboardRoutes = new Set([
  "/dashboard/conversations",
  "/dashboard/analytics",
]);

export default clerkMiddleware(
  async (auth, request) => {
    if (isProtectedRoute(request)) {
      const { orgId } = await auth.protect();
      const path = request.nextUrl.pathname.replace(/\/$/, "");
      if (
        (path === "/dashboard" || path.startsWith("/dashboard/")) &&
        !orgId &&
        !personalDashboardRoutes.has(path)
      ) {
        return NextResponse.redirect(new URL("/onboarding", request.url));
      }
    }
  },
  { signInUrl: "/sign-in" },
);

export const config = {
  matcher: [
    "/((?!_next|[^?]*\\.(?:html?|css|js(?!on)|jpe?g|webp|png|gif|svg|ttf|woff2?|ico|csv|docx?|xlsx?|zip|webmanifest)).*)",
  ],
};
