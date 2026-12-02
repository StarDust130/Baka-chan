# 🛣️ App Router

This folder owns URL routes, layouts and Next.js route boundaries. Route groups
such as `(marketing)` and `(auth)` organize pages without changing their URLs.

Keep `page.tsx` files small and compose substantial UI from `src/features`.
The dashboard layout and `src/proxy.ts` protect organization-specific routes;
public demo/share pages must remain independent of dashboard navigation.
Use framework `loading`, `error` and `not-found` files for route states.
