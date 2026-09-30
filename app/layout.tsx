import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "FX-QUANT // Personal Forex Trading Platform & MT5 Execution Terminal",
  description:
    "Single-user institutional Forex algorithmic trading platform with MetaTrader 5 (MT5) adapter, 5-strategy engine, 15-gate risk & currency exposure engine, zero-lookahead backtester, and trade journal.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className="dark"
    >
      <body className="bg-[#0A0E17] text-[#F1F5F9] antialiased selection:bg-[#3B82F6]/30 selection:text-white">
        {children}
      </body>
    </html>
  );
}
