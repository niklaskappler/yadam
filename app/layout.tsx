import type { Metadata } from "next";
import { type ReactNode, Suspense } from "react";
import { PlayerProvider } from "./player";
import { Shell } from "./shell";
import { WorkspaceProvider } from "./workspace-state";
import "./globals.css";
import "./browse.css";
import "./specimen.css";
import "./presets.css";
import "./files.css";
import "./sounds.css";

export const metadata: Metadata = {
  title: "Yadam",
  description: "Browse and preserve your creative assets.",
  icons: { icon: "data:," },
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return <html lang="en"><body><WorkspaceProvider><PlayerProvider><Suspense><Shell>{children}</Shell></Suspense></PlayerProvider></WorkspaceProvider></body></html>;
}
