import type { Metadata } from "next";
import "./globals.css";
import { TooltipProvider } from "@/components/ui/tooltip";

export const metadata: Metadata = {
  title: "Ravaka Ledger",
  description: "An always-on agent's memory, with receipts.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="flex min-h-full flex-col font-mono">
        <TooltipProvider>{children}</TooltipProvider>
      </body>
    </html>
  );
}
