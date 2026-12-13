import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: 'standalone',
  reactStrictMode: true,
  allowedDevOrigins: ['localhost', ...(process.env.ALLOWED_DEV_ORIGINS || '').split(',').map(host => host.trim()).filter(Boolean)]
};

export default nextConfig;
