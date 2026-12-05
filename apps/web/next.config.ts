import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  experimental: {
    // Reuse a previously visited dynamic dashboard route in the client router
    // cache for a short window instead of re-rendering it from scratch on every
    // back/forward or repeat navigation. This matches the 15s dashboard
    // resource-cache TTL and keeps the shell and cached content on screen.
    staleTimes: { dynamic: 15 },
  },
};

export default nextConfig;
