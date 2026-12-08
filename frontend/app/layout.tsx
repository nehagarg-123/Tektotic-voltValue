import "./globals.css";
import type { ReactNode } from "react";

export const metadata = { title: "VoltValue", description: "EV trade-in battery health estimator" };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
