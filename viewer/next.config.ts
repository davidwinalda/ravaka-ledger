import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // The viewer reads run folders from disk at request time; make sure the
  // committed sample runs are traced into the serverless bundle on Vercel.
  outputFileTracingIncludes: {
    "/**": ["./sample-runs/**/*"],
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
