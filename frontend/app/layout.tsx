import type { Metadata } from "next";
import { Sidebar } from "@/components/sidebar";
import "./globals.css";

export const metadata: Metadata = { title: "ScopePilot AI" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="bg-paper text-ink">
        <div className="min-h-screen md:grid md:grid-cols-[15rem_minmax(0,1fr)]">
          <Sidebar />
          <main className="w-full max-w-7xl p-6 md:p-10">{children}</main>
        </div>
      </body>
    </html>
  );
}
