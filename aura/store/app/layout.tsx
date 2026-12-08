import type { Metadata } from "next";
import { Archivo, Inter } from "next/font/google";
import Header from "@/components/Header";
import Footer from "@/components/Footer";
import AuraChat from "@/components/AuraChat";
import "./globals.css";

const inter = Inter({ subsets: ["latin"], variable: "--font-inter" });
const archivo = Archivo({ subsets: ["latin"], variable: "--font-archivo", weight: ["600", "700", "800"] });

export const metadata: Metadata = {
  title: { default: "AURA Wear — Everyday clothing", template: "%s · AURA Wear" },
  description: "AURA Wear: everyday clothing for men, women, kids and juniors, delivered across Pakistan. A demo store for the AURA customer-support assistant.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${inter.variable} ${archivo.variable}`}>
      <body className="min-h-screen flex flex-col font-sans">
        <div className="bg-ink text-white text-center text-[12px] tracking-wide py-2 px-4">
          Demo store for a university project · Cash on delivery only, no real payments · Free delivery over Rs. 2,000
        </div>
        <Header />
        <main className="flex-1">{children}</main>
        <Footer />
        <AuraChat />
      </body>
    </html>
  );
}
