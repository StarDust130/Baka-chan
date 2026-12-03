import type { Metadata, Viewport } from "next";
import { ClerkProvider } from "@clerk/nextjs";
import { Geist, Geist_Mono } from "next/font/google";
import type { ReactNode } from "react";
import "../styles/tokens.css";
import "../styles/globals.css";
import "../styles/animations.css";
import "../components/shared/shared.css";
import "../features/landing/landing.css";
import "../features/auth/auth.css";
import "../features/dashboard/dashboard.css";
import "../components/states/states.css";
import "../features/demo/demo.css";

const geistSans = Geist({
  subsets: ["latin"],
  variable: "--font-geist-sans",
  display: "swap",
});

const geistMono = Geist_Mono({
  subsets: ["latin"],
  variable: "--font-geist-mono",
  display: "swap",
});

const title = "Baka-chan — Give intelligence a voice.";
const description =
  "Create intelligent voice agents that listen, understand and act on your business knowledge.";

export const metadata: Metadata = {
  title: {
    default: title,
    template: "%s — Baka-chan",
  },
  description,
  applicationName: "Baka-chan",
  openGraph: {
    title,
    description,
    type: "website",
    siteName: "Baka-chan",
  },
  twitter: {
    title,
    description,
    card: "summary",
  },
};

export const viewport: Viewport = {
  colorScheme: "dark light",
  themeColor: [
    { media: "(prefers-color-scheme: dark)", color: "#171717" },
    { media: "(prefers-color-scheme: light)", color: "#F5F2E9" },
  ],
};

const themeScript = `
(function () {
  var root = document.documentElement;
  var mode = "system";
  try {
    var stored = window.localStorage.getItem("baka-theme-mode");
    if (!stored) stored = window.localStorage.getItem("baka-theme");
    if (stored === "light" || stored === "dark" || stored === "system") {
      mode = stored;
    }
  } catch (error) {
    void error;
  }
  var theme = mode;
  if (mode === "system") {
    try {
      theme = window.matchMedia("(prefers-color-scheme: light)").matches
        ? "light"
        : "dark";
    } catch (error) {
      theme = "dark";
    }
  }
  root.dataset.theme = theme;
  root.dataset.themeMode = mode;
  if ("IntersectionObserver" in window) {
    root.classList.add("js");
  }
})();
`;

export default function RootLayout({ children }: { children: ReactNode }) {
  const publishableKey = process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY;
  return (
    <html
      lang="en"
      data-theme="dark"
      data-theme-mode="system"
      className={`${geistSans.variable} ${geistMono.variable}`}
      suppressHydrationWarning
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
      </head>
      <body>
        <a className="skip-link" href="#main">
          Skip to content
        </a>
        {publishableKey ? (
          <ClerkProvider publishableKey={publishableKey}>
            {children}
          </ClerkProvider>
        ) : (
          children
        )}
      </body>
    </html>
  );
}
