import "../styles/globals.css";
import "katex/dist/katex.min.css";

import type { Metadata } from "next";
import { Sidebar } from "@/components/layout/Sidebar";
import { TopStrip } from "@/components/layout/TopStrip";
import { PageTransition } from "@/components/layout/PageTransition";
import { CinematicProvider } from "@/components/Cinematic";

export const metadata: Metadata = {
  title: "JEE PYQ Mastery",
  description: "JEE practice dashboard"
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <CinematicProvider>
          <div className="app-shell">
            <Sidebar />
            <main className="content">
              <TopStrip />
              <div style={{ marginTop: 24 }}>
                <PageTransition>{children}</PageTransition>
              </div>
            </main>
          </div>
        </CinematicProvider>
      </body>
    </html>
  );
}
