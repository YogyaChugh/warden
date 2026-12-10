import type { Metadata } from "next";
import { Nav, Providers } from "@/components/providers";
import "./globals.css";

export const metadata: Metadata = { title: "Warden", description: "A watchdog for teams of AI agents" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return <html lang="en"><body><Nav /><Providers>{children}</Providers></body></html>;
}
