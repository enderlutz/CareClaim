import type { Metadata } from "next";
import { Inter } from "next/font/google";
import { ConfigureAmplify } from "@/components/ConfigureAmplify";
import "./globals.css";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
  display: "swap",
});

export const metadata: Metadata = {
  title: {
    default: "ARIA — Autonomous Revenue Intelligence Agent",
    template: "%s | ARIA",
  },
  description:
    "AI-native revenue cycle management platform for home health agencies. Powered by CareClaim.",
  keywords: ["home health", "revenue cycle management", "medical coding", "AI coding", "PDGM"],
  authors: [{ name: "CareClaim", url: "https://careclaim.ai" }],
  robots: { index: false, follow: false },
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className={inter.variable}>
      <head>
        <link rel="icon" href="/favicon.ico" />
        <meta name="viewport" content="width=device-width, initial-scale=1" />
      </head>
      <body className="bg-gray-50 text-gray-900 antialiased">
        <ConfigureAmplify />
        {children}
      </body>
    </html>
  );
}
