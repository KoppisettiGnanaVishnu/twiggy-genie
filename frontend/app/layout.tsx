import type { Metadata, Viewport } from "next";
import { Anek_Latin, Kalam } from "next/font/google";
import "./globals.css";

const anek = Anek_Latin({ subsets: ["latin"], axes: ["wdth"], variable: "--anek" });
const kalam = Kalam({ subsets: ["latin"], weight: ["400", "700"], variable: "--kalam" });

export const metadata: Metadata = {
  title: "Twiggy Genie: khana khaya?",
  description: "Order food by chatting. Genie respects your diet and allergies, and never orders without your yes.",
};
export const viewport: Viewport = { themeColor: "#1d1310", width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${anek.variable} ${kalam.variable}`}>
      <body>{children}</body>
    </html>
  );
}
