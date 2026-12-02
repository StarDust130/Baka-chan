"use client";

import { ErrorState } from "../components/states/app-states";

export default function RouteError({
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <ErrorState
      kind="error"
      title="A small system hiccup."
      description="Something interrupted this page. You can try again, or head back to a safe place."
      onRetry={reset}
    />
  );
}
