import BackendGate from "@/components/BackendGate";
import type { Metadata } from "next";
import "./globals.css";
import ToasterProvider from "@/components/ToasterProvider";

export const metadata: Metadata = {
  title: "AURA — AI Customer Service Platform",
  description: "Automated Understanding and Realtime Analytics",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="h-full">
      <body className="h-full antialiased">
        <BackendGate>{children}</BackendGate>
        <ToasterProvider />
      </body>
    </html>
  );
}
