import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "IndexPilot AI — Index Governance Workbench",
  description:
    "Index governance workbench for methodology audits, rebalance diffs, corporate-action divisor math, and concentration risk.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body className="antialiased">{children}</body>
    </html>
  );
}
