import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import { Suspense } from "react";

import { SessionProvider } from "@/components/session";
import { Shell } from "@/components/shell";
import { THEME_SCRIPT } from "@/lib/theme-script";

import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: { default: "AML Case Manager", template: "%s · AML Case Manager" },
  description: "Graph-based anti-money-laundering detection and case management",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      data-theme="dark"
      suppressHydrationWarning
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body className="min-h-full">
        <SessionProvider>
          <Suspense>
            <Shell>{children}</Shell>
          </Suspense>
        </SessionProvider>
      </body>
    </html>
  );
}
