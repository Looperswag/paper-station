import type { Metadata } from "next";
import { Courier_Prime, Special_Elite } from "next/font/google";
import "./globals.css";

const courier = Courier_Prime({
  weight: ["400", "700"],
  subsets: ["latin"],
  variable: "--font-typewriter",
  display: "swap",
});

const elite = Special_Elite({
  weight: "400",
  subsets: ["latin"],
  variable: "--font-stamp",
  display: "swap",
});

export const metadata: Metadata = {
  title: "前沿论文情报站 · Paper Station",
  description: "每日 Top5 前沿论文情报 · 复古电报纸阅读台",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="zh-CN" className={`${courier.variable} ${elite.variable}`}>
      <body className="font-typewriter min-h-screen antialiased" suppressHydrationWarning>
        <div className="grain-overlay" aria-hidden />
        {children}
      </body>
    </html>
  );
}
