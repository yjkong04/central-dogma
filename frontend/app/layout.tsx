import type { Metadata } from "next";
import "@fontsource/ibm-plex-sans/400.css";
import "@fontsource/ibm-plex-sans/600.css";
import "@fontsource/ibm-plex-serif/400.css";
import "./globals.css";

export const metadata: Metadata = {
  title: "Central Dogma: answers from research papers, with sources",
  description:
    "Ask a question about biomedical research papers and check the passages and figures each answer cites.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
