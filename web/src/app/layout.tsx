import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";

import { Toaster } from "@/components/ui/sonner";
import "./globals.css";

// Brin's own font files (SIL Open Font License, see fonts/*-OFL.txt): no request to Google at build time.
const geist = localFont({ src: "./fonts/Geist-wght.ttf", variable: "--font-geist", weight: "100 900", display: "swap" });
const fraunces = localFont({ src: "./fonts/Fraunces-wght.ttf", variable: "--font-fraunces", weight: "100 900", display: "swap" });

export const metadata: Metadata = {
  title: { default: "Content engine", template: "%s · Content engine" },
  robots: { index: false, follow: false },
  icons: { icon: "/app-icon.svg" },
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#F7F6F2" },
    { media: "(prefers-color-scheme: dark)", color: "#0A1220" },
  ],
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${geist.variable} ${fraunces.variable} h-full antialiased`}>
      <body className="flex min-h-full flex-col">
        {children}
        <Toaster position="top-center" />
      </body>
    </html>
  );
}
