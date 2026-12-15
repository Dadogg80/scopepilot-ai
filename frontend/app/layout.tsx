import type { Metadata } from "next";
import { AppShell } from "@/components/app-shell";
import { ThemeScript } from "@/components/theme";
import "./globals.css";

export const metadata: Metadata = { title: "ScopePilot AI" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    // suppressHydrationWarning: the theme script may set the "dark" class on <html> before React hydrates.
    <html lang="en" suppressHydrationWarning>
      <head>
        <ThemeScript />
      </head>
      <body className="bg-paper text-ink">
        <AppShell>{children}</AppShell>
      </body>
    </html>
  );
}
