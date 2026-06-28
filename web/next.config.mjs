/** @type {import('next').NextConfig} */
const API_BASE = process.env.NEXT_PUBLIC_API_BASE || "http://127.0.0.1:8077";

const nextConfig = {
  reactStrictMode: true,
  // 关闭 Next.js 左下角开发指示器（那个英文 Dev Tools 浮层）；真正的报错红框不受影响
  devIndicators: false,
  // 开发期把 /api/* 代理到 FastAPI，避免跨域并让 SSE 同源
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_BASE}/api/:path*` }];
  },
};

export default nextConfig;
