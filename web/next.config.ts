import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Chỉ image Docker cần bản đóng gói riêng; `next start` không chạy được bản này.
  output: process.env.BUILD_STANDALONE ? "standalone" : undefined,
  agentRules: false,
  poweredByHeader: false,
};

export default nextConfig;
