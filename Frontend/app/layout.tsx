import type { Metadata } from "next";
import { Archivo, Azeret_Mono } from "next/font/google";

import "./globals.css";
import { AuthProvider } from "../lib/auth";

const display = Archivo({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700", "800", "900"],
  variable: "--font-display",
  display: "swap",
});

const mono = Azeret_Mono({
  subsets: ["latin"],
  weight: ["400", "500", "700"],
  variable: "--font-azeret-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Creative Roulette",
  description: "You don't choose the brief. The brief chooses you. Deliberate creative practice under constraint.",
  openGraph: {
    title: "Creative Roulette",
    description: "The machine creates the problem. You create the solution.",
    type: "website",
  },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${display.variable} ${mono.variable}`}>
      <body className="grain min-h-dvh antialiased">
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
