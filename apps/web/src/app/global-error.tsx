"use client";

import "./global-error.css";
import Link from "next/link";

export default function GlobalError({
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <html lang="en">
      <body className="global-error-page">
        <main className="global-error-page__content">
          <svg
            className="global-error-page__robot"
            viewBox="0 0 64 64"
            fill="none"
            aria-hidden="true"
          >
            <path
              d="M32 7v7M27 7h10M13 21h38v29H13zM18 27h10v10H18zM36 27h10v10H36zM22 44h20M8 28h5M51 28h5"
              stroke="currentColor"
              strokeWidth="3"
              strokeLinecap="square"
              strokeLinejoin="miter"
            />
            <path d="M21 31h4M39 31h4M30 43h4" stroke="currentColor" strokeWidth="3" />
          </svg>
          <p className="global-error-page__eyebrow">Baka-chan needs a moment</p>
          <h1>We hit an unexpected error.</h1>
          <p>The page could not recover on its own. Please try loading it again.</p>
          <button type="button" onClick={() => reset()}>
            Try again
          </button>
          <Link href="/">Back to Baka-chan</Link>
        </main>
      </body>
    </html>
  );
}
