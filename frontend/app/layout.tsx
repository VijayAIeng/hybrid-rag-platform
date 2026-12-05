import "./globals.css";
import type { Metadata } from "next";

export const metadata: Metadata = { title: "Enterprise RAG", description: "Chat with your documents" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
