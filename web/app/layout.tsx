import type { Metadata } from "next";
import {
  Hind_Vadodara,
  JetBrains_Mono,
  Noto_Sans_Devanagari,
  Plus_Jakarta_Sans,
} from "next/font/google";
import "./globals.css";

const plusJakarta = Plus_Jakarta_Sans({
  variable: "--font-plus-jakarta",
  subsets: ["latin"],
});

const hindVadodara = Hind_Vadodara({
  weight: "400",
  variable: "--font-hind-vadodara",
  subsets: ["gujarati", "latin"],
});

const notoSansDevanagari = Noto_Sans_Devanagari({
  weight: "400",
  variable: "--font-noto-devanagari",
  subsets: ["devanagari", "latin"],
});

const jetBrainsMono = JetBrains_Mono({
  variable: "--font-jetbrains-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "ZeroReject — PM-KISAN Pre-check",
  description: "A clear pre-check for every PM-KISAN application.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${plusJakarta.variable} ${hindVadodara.variable} ${notoSansDevanagari.variable} ${jetBrainsMono.variable} dark h-full antialiased`}
    >
      <body className="min-h-full">{children}</body>
    </html>
  );
}
