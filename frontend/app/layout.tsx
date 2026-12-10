import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "ORION — Autonomous Research & Action Operator",
  description:
    "Give ORION a goal: watch it plan, call tools, self-correct, and deliver a cited brief.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>
        <a href="#main-content" className="skip-link">
          Skip to main content
        </a>
        {children}
      </body>
    </html>
  );
}
