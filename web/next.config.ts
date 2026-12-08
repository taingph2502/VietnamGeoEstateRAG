import type { NextConfig } from "next";

const isDevelopment = process.env.NODE_ENV === "development";

// Khóa AI nằm trong trình duyệt, nên trang chỉ được gửi dữ liệu về chính nó.
// Next.js chèn script nội tuyến; chặn chúng phải dùng nonce và bỏ trang dựng sẵn.
const POLICY = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${isDevelopment ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: https://*.batdongsan.com.vn",
  "object-src 'none'",
  "base-uri 'none'",
  "form-action 'self'",
  "frame-ancestors 'none'",
].join("; ");

const nextConfig: NextConfig = {
  // Chỉ image Docker cần bản đóng gói riêng; `next start` không chạy được bản này.
  output: process.env.BUILD_STANDALONE ? "standalone" : undefined,
  agentRules: false,
  poweredByHeader: false,
  headers: async () => [
    {
      source: "/:path*",
      headers: [
        { key: "Content-Security-Policy", value: POLICY },
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "Referrer-Policy", value: "same-origin" },
      ],
    },
  ],
};

export default nextConfig;
