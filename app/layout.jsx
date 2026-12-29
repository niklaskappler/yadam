import { Suspense } from "react";
import { Shell } from "./shell";
import { WorkspaceProvider } from "./workspace-state";
import "./globals.css";
import "./browse.css";
import "./specimen.css";
import "./presets.css";

export const metadata = {
  title: "Yadam",
  description: "Browse and preserve your creative assets.",
  icons: { icon: "data:," },
};

export default function RootLayout({ children }) {
  return <html lang="en"><body><WorkspaceProvider><Suspense><Shell>{children}</Shell></Suspense></WorkspaceProvider></body></html>;
}
