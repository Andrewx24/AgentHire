import type { Metadata } from "next";
import Link from "next/link";
import { Nav } from "@/components/Nav";
import "./globals.css";

export const metadata: Metadata = {
  title: "AgentHire",
  description: "Turn a job description into a ranked shortlist of real public profiles.",
  icons: { icon: "/icon.svg" },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <a className="skip" href="#content">
          Skip to content
        </a>
        <div className="shell">
          <header className="topbar">
            <Link className="brand" href="/">
              <strong>AgentHire</strong>
              <span>Public profiles, scored against the job</span>
            </Link>
            <Nav />
          </header>
          <main id="content">{children}</main>
        </div>
      </body>
    </html>
  );
}
