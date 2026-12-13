import type { Metadata } from "next";
import { SettingsProvider } from "@/components/settings-context";
import { MeetingRecoveryNotice } from "@/components/meeting-recovery-notice";
import { Sidebar } from "@/components/sidebar";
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
        <SettingsProvider>
          <a href="#content" className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:m-2 focus:rounded-md focus:bg-white focus:px-3 focus:py-2 focus:text-navy">Skip to content</a>
          <div className="min-h-screen md:grid md:grid-cols-[15rem_minmax(0,1fr)]">
            <Sidebar />
            <main id="content" className="mx-auto w-full max-w-7xl p-4 sm:p-6 md:p-10"><MeetingRecoveryNotice />{children}</main>
          </div>
        </SettingsProvider>
      </body>
    </html>
  );
}
