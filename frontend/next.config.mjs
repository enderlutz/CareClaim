/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  images: {
    remotePatterns: [
      {
        protocol: "https",
        hostname: "*.amazonaws.com",
      },
    ],
  },
  async headers() {
    return [
      {
        source: "/(.*)",
        headers: [
          { key: "X-Frame-Options", value: "DENY" },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          {
            key: "Permissions-Policy",
            value: "camera=(), microphone=(), geolocation=()",
          },
          // HIPAA §164.312(a)(2)(iii) — prevent PHI from sitting in browser cache
          {
            key: "Cache-Control",
            value: "no-store, no-cache, must-revalidate, private",
          },
          // HIPAA transmission security — force HTTPS (active in production)
          {
            key: "Strict-Transport-Security",
            value: "max-age=31536000; includeSubDomains; preload",
          },
          // Prevent XSS attacks that could expose PHI
          { key: "X-XSS-Protection", value: "1; mode=block" },
        ],
      },
    ];
  },
  env: {
    NEXT_PUBLIC_APP_NAME: "ARIA",
    NEXT_PUBLIC_APP_VERSION: "1.0.0",
  },
};

export default nextConfig;
