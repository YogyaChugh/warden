import type { NextConfig } from "next";

// Set when the dashboard and the API share one address (the hosted demo): /api is passed on to the API.
const proxy = process.env.API_PROXY;

const nextConfig: NextConfig = {
  output: "standalone",
  turbopack: { rules: { "*.css": { loaders: ["@tailwindcss/turbopack"], as: "*.css" } } },
  ...(proxy ? {
    compress: false, // compression would hold back the live event stream
    rewrites: async () => [{ source: "/api/:path*", destination: `${proxy}/api/:path*` }],
  } : {}),
};

export default nextConfig;
