import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";

import { Backdrop } from "@/components/dashboard/backdrop";
import { ThemeProvider } from "@/components/theme-provider";
import { Toaster } from "@/components/ui/sonner";
import "./globals.css";

// Brin's own font files (SIL Open Font License, see fonts/*-OFL.txt): no request to Google at build time.
const geist = localFont({ src: "./fonts/Geist-wght.ttf", variable: "--font-geist", weight: "100 900", display: "swap" });
const fraunces = localFont({ src: "./fonts/Fraunces-wght.ttf", variable: "--font-fraunces", weight: "100 900", display: "swap" });

export const metadata: Metadata = {
  title: { default: "Brin content engine", template: "%s · Brin content engine" },
  robots: { index: false, follow: false },
  icons: { icon: "/app-icon.svg" },
};

export const viewport: Viewport = {
  themeColor: "#F7F6F2", // light by default; the switch in the header turns it dark
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    // suppressHydrationWarning: next-themes sets the theme class before React loads.
    <html lang="en" className={`${geist.variable} ${fraunces.variable} h-full antialiased`} suppressHydrationWarning>
      <body className="flex min-h-full flex-col">
        <ThemeProvider>
          <Backdrop />
          {children}
          {/* Bottom right: a message never covers the navigation. */}
          <Toaster position="bottom-right" />
        </ThemeProvider>
      </body>
    </html>
  );
}
